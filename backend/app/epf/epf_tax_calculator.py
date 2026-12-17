"""EPF Withdrawal Taxability & Section 192A TDS Calculator (Independent of Eligibility)."""

from __future__ import annotations

from datetime import date
from decimal import Decimal, ROUND_HALF_UP
from typing import Any, Dict, List, Optional

from app.epf.epf_regulatory_registry import get_operative_rule
from app.epf.epf_service_calculator import ServiceTimelineResult
from app.epf.epf_withdrawal_rules import (
    CalculationResult,
    EligibilityStatus,
    TWO_PLACES,
)


def calculate_epf_tax(
    service: ServiceTimelineResult,
    withdrawal_amount: Decimal,
    as_of_date: date,
    member_declarations: Optional[Dict[str, Any]] = None,
) -> CalculationResult:
    decls = member_declarations or {}
    rule = get_operative_rule(as_of_date, "TAX")
    assert rule is not None

    exempt_months = int(rule.parameters["continuous_service_exempt_months"])
    tds_threshold = Decimal(str(rule.parameters["tds_threshold"]))
    tds_pan_rate = Decimal(str(rule.parameters["tds_rate_with_pan"])) / Decimal("100")
    tds_nopan_rate = Decimal(str(rule.parameters["tds_rate_without_pan"])) / Decimal("100")

    cont_months = service.continuous_service_for_tax_months
    pan_available = decls.get("pan_available")
    form_15gh = bool(decls.get("form_15gh_submitted", False))
    involuntary_exit = bool(decls.get("exit_due_to_ill_health_or_closure", False))

    missing_info: List[str] = []
    if pan_available is None:
        missing_info.append("PAN availability not confirmed (affects Section 192A TDS rate: 10% vs 20%).")

    if cont_months >= exempt_months or involuntary_exit:
        reason = (
            f"Aggregate continuous service is {cont_months} months (>= {exempt_months} months / 5 years), including transferred prior EPF accounts."
            if cont_months >= exempt_months
            else "Exit due to ill health / employer closure / beyond member control (exempt under Fourth Schedule Rule 8)."
        )
        return CalculationResult(
            category="TAX_IMPLICATIONS",
            eligibility_status=EligibilityStatus.ELIGIBLE,  # Represents TAX_EXEMPT
            eligible_amount=Decimal("0.00"),  # Estimated TDS = 0
            restricted_amount=Decimal("0.00"),
            minimum_retained_amount=Decimal("0.00"),
            earliest_eligibility_date=None,
            applicable_rule=rule.legal_provision,
            rule_version=rule.rule_id,
            calculation_breakdown={
                "tax_status": "EXEMPT",
                "estimated_tds": 0.0,
                "continuous_service_months": cont_months,
                "required_exempt_months": exempt_months,
                "reason": reason,
            },
            missing_information=missing_info,
            assumptions=["Exemption assumes previous PF accounts were duly transferred to maintain continuity."],
            source_references=[rule.source_url],
        )

    # < 5 years continuous service -> Taxable
    if withdrawal_amount < tds_threshold:
        tds = Decimal("0.00")
        tds_note = f"Withdrawal (₹{withdrawal_amount:,.2f}) is below ₹50,000 Section 192A TDS threshold, so no TDS is deducted; however, the withdrawal remains TAXABLE in ITR."
    elif form_15gh and pan_available is True:
        tds = Decimal("0.00")
        tds_note = "Form 15G/15H submitted with PAN: TDS is ₹0, but taxability depends on total taxable income."
    else:
        rate = tds_nopan_rate if pan_available is False else tds_pan_rate
        tds = (withdrawal_amount * rate).quantize(TWO_PLACES, rounding=ROUND_HALF_UP)
        tds_note = f"Taxable withdrawal >= ₹50,000 with < 5 years continuous service: TDS @ {float(rate * 100):.0f}% under Sec 192A."

    return CalculationResult(
        category="TAX_IMPLICATIONS",
        eligibility_status=EligibilityStatus.CONDITIONALLY_ELIGIBLE,  # Represents TAXABLE
        eligible_amount=tds,  # Estimated TDS amount
        restricted_amount=Decimal("0.00"),
        minimum_retained_amount=Decimal("0.00"),
        earliest_eligibility_date=None,
        applicable_rule=rule.legal_provision,
        rule_version=rule.rule_id,
        calculation_breakdown={
            "tax_status": "TAXABLE",
            "estimated_tds": float(tds),
            "withdrawal_amount_tested": float(withdrawal_amount),
            "continuous_service_months": cont_months,
            "required_exempt_months": exempt_months,
            "pan_available": pan_available,
            "form_15gh_submitted": form_15gh,
            "reason": tds_note,
        },
        missing_information=missing_info,
        assumptions=["No TDS (under ₹50,000 or Form 15G/15H) does NOT mean the withdrawal is tax-exempt."],
        source_references=[rule.source_url],
    )
