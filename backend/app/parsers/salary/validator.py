from __future__ import annotations

from dataclasses import dataclass, field
from decimal import Decimal
from typing import Dict, List, Optional

from app.parsers.salary.base import ParsedSalarySlip


@dataclass
class ValidationIssue:
    rule_id: str
    severity: str  # HIGH | MEDIUM | LOW
    title: str
    description: str
    expected: Optional[str] = None
    actual: Optional[str] = None


@dataclass
class ValidationReport:
    status: str  # PARSED_OK | PARSED_WITH_WARNINGS | REQUIRES_REVIEW | UNSUPPORTED_FORMAT
    issues: List[ValidationIssue] = field(default_factory=list)


def _indian_fy_key(year: Optional[int], month: Optional[int]) -> Optional[int]:
    if not year or not month:
        return None
    return year if month >= 4 else year - 1


class SalaryValidator:
    """Deterministic arithmetic, structural, and YTD validator for parsed payslips."""

    def __init__(self, rounding_tolerance: Decimal = Decimal("1.00")) -> None:
        self.rounding_tolerance = rounding_tolerance

    def validate(
        self,
        slip: ParsedSalarySlip,
        previous_slip: Optional[ParsedSalarySlip] = None,
    ) -> ValidationReport:
        if slip.status == "UNSUPPORTED_FORMAT":
            return ValidationReport(
                status="UNSUPPORTED_FORMAT",
                issues=[
                    ValidationIssue(
                        rule_id="SAL_UNSUPPORTED_FORMAT",
                        severity="HIGH",
                        title="Unsupported payslip format",
                        description="; ".join(slip.warnings) or "No matching payslip parser found.",
                    )
                ],
            )

        issues: List[ValidationIssue] = []

        # 1. Structural checks
        if not slip.metadata.employer_name:
            issues.append(
                ValidationIssue(
                    rule_id="SAL_MISSING_EMPLOYER",
                    severity="HIGH",
                    title="Missing employer name",
                    description="Employer could not be extracted from the payslip.",
                )
            )
        if not slip.metadata.pay_period or not slip.metadata.payslip_month or not slip.metadata.payslip_year:
            issues.append(
                ValidationIssue(
                    rule_id="SAL_MISSING_PERIOD",
                    severity="HIGH",
                    title="Missing salary period",
                    description="Payslip month/year could not be determined.",
                )
            )
        else:
            m, y = slip.metadata.payslip_month, slip.metadata.payslip_year
            if not (1 <= m <= 12) or not (1990 <= y <= 2100):
                issues.append(
                    ValidationIssue(
                        rule_id="SAL_INVALID_PERIOD",
                        severity="HIGH",
                        title="Invalid salary month or year",
                        description=f"Extracted period {y}-{m:02d} is out of expected bounds.",
                    )
                )

        if not slip.earnings:
            issues.append(
                ValidationIssue(
                    rule_id="SAL_MISSING_EARNINGS",
                    severity="HIGH",
                    title="No earnings extracted",
                    description="No earnings line items were found in the payslip.",
                )
            )
        if slip.net_salary is None:
            issues.append(
                ValidationIssue(
                    rule_id="SAL_MISSING_NET_SALARY",
                    severity="HIGH",
                    title="Missing net salary",
                    description="Net salary / net payable value was not found.",
                )
            )
        elif slip.net_salary < Decimal("0.00"):
            issues.append(
                ValidationIssue(
                    rule_id="SAL_NEGATIVE_NET_SALARY",
                    severity="HIGH",
                    title="Negative net salary",
                    description=f"Net salary is negative ({slip.net_salary}).",
                )
            )

        for comp in slip.earnings + slip.deductions:
            if (
                comp.amount < Decimal("0.00")
                and comp.category not in ("espp_deduction", "other_recoveries")
                and "rsu" not in comp.original_label.lower()
            ):
                issues.append(
                    ValidationIssue(
                        rule_id="SAL_NEGATIVE_COMPONENT",
                        severity="MEDIUM",
                        title=f"Negative amount on {comp.original_label}",
                        description="Component has a negative value; verify whether it is a payroll reversal/adjustment.",
                        actual=str(comp.amount),
                    )
                )
            if comp.is_unknown:
                issues.append(
                    ValidationIssue(
                        rule_id="SAL_UNKNOWN_COMPONENT",
                        severity="LOW",
                        title=f"Unmapped component: {comp.original_label}",
                        description="Label was preserved as unknown; map it to a standard category during review.",
                    )
                )

        # 2. Arithmetic checks (never auto-correct)
        if slip.earnings and slip.total_earnings is not None:
            e_sum = sum((c.amount for c in slip.earnings), Decimal("0.00"))
            diff = abs(e_sum - slip.total_earnings)
            if diff > self.rounding_tolerance:
                issues.append(
                    ValidationIssue(
                        rule_id="SAL_EARNINGS_MISMATCH",
                        severity="HIGH",
                        title="Earnings sum mismatch",
                        description="Sum of extracted earnings does not match reported total earnings.",
                        expected=str(slip.total_earnings),
                        actual=str(e_sum),
                    )
                )

        if slip.deductions and slip.total_deductions is not None:
            d_sum = sum((c.amount for c in slip.deductions), Decimal("0.00"))
            diff = abs(d_sum - slip.total_deductions)
            if diff > self.rounding_tolerance:
                issues.append(
                    ValidationIssue(
                        rule_id="SAL_DEDUCTIONS_MISMATCH",
                        severity="HIGH",
                        title="Deductions sum mismatch",
                        description="Sum of extracted deductions does not match reported total deductions.",
                        expected=str(slip.total_deductions),
                        actual=str(d_sum),
                    )
                )

        if (
            slip.total_earnings is not None
            and slip.total_deductions is not None
            and slip.net_salary is not None
        ):
            rsu_adj = sum(
                (c.amount for c in slip.statutory_summaries if c.category == "rsu_withholding_adjustment"),
                Decimal("0.00"),
            )
            net_calc = slip.total_earnings - slip.total_deductions + rsu_adj
            diff = abs(net_calc - slip.net_salary)
            if diff > self.rounding_tolerance:
                issues.append(
                    ValidationIssue(
                        rule_id="SAL_NET_MISMATCH",
                        severity="HIGH",
                        title="Net salary arithmetic mismatch",
                        description="Total earnings minus total deductions does not match reported net salary.",
                        expected=str(slip.net_salary),
                        actual=str(net_calc),
                    )
                )

        # 3. YTD progression check within the same employer & Indian FY
        if previous_slip is not None:
            cur_fy = _indian_fy_key(slip.metadata.payslip_year, slip.metadata.payslip_month)
            prev_fy = _indian_fy_key(previous_slip.metadata.payslip_year, previous_slip.metadata.payslip_month)
            same_emp = (
                (slip.metadata.employer_name or "").lower()
                == (previous_slip.metadata.employer_name or "").lower()
            )
            if same_emp and cur_fy is not None and cur_fy == prev_fy:
                if (
                    slip.ytd_earnings is not None
                    and previous_slip.ytd_earnings is not None
                    and slip.ytd_earnings < previous_slip.ytd_earnings
                ):
                    issues.append(
                        ValidationIssue(
                            rule_id="SAL_YTD_DECREASE",
                            severity="MEDIUM",
                            title="YTD earnings decreased within same FY",
                            description="YTD earnings are lower than the prior month in the same financial year; verify for payroll reversal or adjustment.",
                            expected=f">= {previous_slip.ytd_earnings}",
                            actual=str(slip.ytd_earnings),
                        )
                    )

        has_high = any(i.severity == "HIGH" for i in issues)
        if has_high:
            status = "REQUIRES_REVIEW"
        elif issues:
            status = "PARSED_WITH_WARNINGS"
        else:
            status = "PARSED_OK"

        return ValidationReport(status=status, issues=issues)
