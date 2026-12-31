"""Form 31 Partial EPF Withdrawal Calculator (Essential Needs, Housing Needs, Special Circumstances)."""

from __future__ import annotations

from datetime import date
from decimal import Decimal, ROUND_HALF_UP
from typing import Any, Dict, List, Optional

from app.epf.epf_regulatory_registry import get_operative_rule, get_operative_rules
from app.epf.epf_service_calculator import ServiceTimelineResult
from app.epf.epf_withdrawal_rules import (
    CalculationResult,
    EligibilityStatus,
    EpfBalanceSnapshot,
    TWO_PLACES,
    d2,
)


OCT_2025_EFFECTIVE_DATE = date(2025, 10, 13)


def _eval_post_2025(
    service: ServiceTimelineResult,
    bal: EpfBalanceSnapshot,
    as_of_date: date,
    decls: Dict[str, Any],
) -> CalculationResult:
    rule = get_operative_rule(as_of_date, "PARTIAL_ESSENTIAL")
    assert rule is not None

    min_service = int(rule.parameters["min_service_months"])
    retention_pct = Decimal(str(rule.parameters["min_retention_pct"])) / Decimal("100")
    max_pct = Decimal("1.00") - retention_pct

    total_bal = bal.total_epf_balance
    min_retained = (total_bal * retention_pct).quantize(TWO_PLACES, rounding=ROUND_HALF_UP)
    max_withdrawable = max(Decimal("0.00"), (total_bal - min_retained).quantize(TWO_PLACES, rounding=ROUND_HALF_UP))

    svc_months = service.total_epf_service_months
    prev_edu = int(decls.get("previous_education_withdrawals", 0))
    prev_mar = int(decls.get("previous_marriage_withdrawals", 0))
    prev_housing = int(decls.get("previous_housing_withdrawals", 0))
    prev_special_fy = int(decls.get("previous_special_withdrawals_fy", bal.previous_withdrawals_in_current_fy))

    housing_max = int(rule.parameters.get("housing_max_count", 5))
    edu_rem = max(0, int(rule.parameters["education_max_count"]) - prev_edu)
    mar_rem = max(0, int(rule.parameters["marriage_max_count"]) - prev_mar)
    spec_rem = max(0, int(rule.parameters["special_max_per_fy"]) - prev_special_fy)
    housing_rem = max(0, housing_max - prev_housing)

    service_ok = svc_months >= min_service
    earliest_date: Optional[date] = None
    if not service_ok and service.timeline:
        first_doj = next((r.date_of_joining for r in service.timeline if r.date_of_joining), None)
        if first_doj:
            from app.epf.epf_withdrawal_rules import add_months
            earliest_date = add_months(first_doj, min_service)

    sub_categories: List[Dict[str, Any]] = [
        {
            "category": "Essential Needs — Medical / Illness",
            "eligible": service_ok and total_bal > 0,
            "max_amount": float(max_withdrawable if service_ok else Decimal("0.00")),
            "remaining_count": None,
            "conditions": [f"Minimum {min_service} months EPF service ({svc_months}m completed).", "25% minimum balance retention."],
        },
        {
            "category": "Essential Needs — Education",
            "eligible": service_ok and edu_rem > 0 and total_bal > 0,
            "max_amount": float(max_withdrawable if (service_ok and edu_rem > 0) else Decimal("0.00")),
            "remaining_count": edu_rem,
            "conditions": [f"Up to {rule.parameters['education_max_count']} times ({edu_rem} remaining).", f"Minimum {min_service} months service."],
        },
        {
            "category": "Essential Needs — Marriage",
            "eligible": service_ok and mar_rem > 0 and total_bal > 0,
            "max_amount": float(max_withdrawable if (service_ok and mar_rem > 0) else Decimal("0.00")),
            "remaining_count": mar_rem,
            "conditions": [f"Up to {rule.parameters['marriage_max_count']} times ({mar_rem} remaining).", f"Minimum {min_service} months service."],
        },
        {
            "category": "Housing Needs (Purchase / Construction / Loan / Renovation)",
            "eligible": service_ok and housing_rem > 0 and total_bal > 0,
            "max_amount": float(max_withdrawable if (service_ok and housing_rem > 0) else Decimal("0.00")),
            "remaining_count": housing_rem,
            "conditions": [
                f"Up to {housing_max} times ({housing_rem} remaining).",
                f"Minimum {min_service} months service.",
                "Subject to property ownership / home-loan eligibility conditions.",
            ],
        },
        {
            "category": "Special Circumstances (No Specific Reason Required)",
            "eligible": service_ok and spec_rem > 0 and total_bal > 0,
            "max_amount": float(max_withdrawable if (service_ok and spec_rem > 0) else Decimal("0.00")),
            "remaining_count": spec_rem,
            "conditions": [
                f"Up to {rule.parameters['special_max_per_fy']} times per financial year ({spec_rem} remaining this FY).",
                f"Minimum {min_service} months service; 25% minimum balance retention.",
            ],
        },
    ]

    any_eligible = any(sc["eligible"] for sc in sub_categories)
    if decls.get("is_deceased"):
        status = EligibilityStatus.REQUIRES_LEGAL_REVIEW
        eligible_amt = Decimal("0.00")
    elif total_bal <= 0:
        status = EligibilityStatus.NOT_ELIGIBLE
        eligible_amt = Decimal("0.00")
    elif not service_ok:
        status = EligibilityStatus.NOT_ELIGIBLE
        eligible_amt = Decimal("0.00")
    elif any_eligible:
        status = EligibilityStatus.ELIGIBLE
        eligible_amt = max_withdrawable
    else:
        status = EligibilityStatus.NOT_ELIGIBLE
        eligible_amt = Decimal("0.00")

    restricted = (total_bal - eligible_amt).quantize(TWO_PLACES)
    missing_info: List[str] = []
    if "previous_education_withdrawals" not in decls and "previous_marriage_withdrawals" not in decls:
        missing_info.append("Prior Form 31 claim counts (education/marriage/housing) inferred from passbook withdrawals; confirm if earlier unlinked claims exist.")

    return CalculationResult(
        category="PARTIAL_WITHDRAWAL",
        eligibility_status=status,
        eligible_amount=eligible_amt,
        restricted_amount=restricted,
        minimum_retained_amount=min_retained if status == EligibilityStatus.ELIGIBLE else total_bal,
        earliest_eligibility_date=earliest_date,
        applicable_rule=rule.legal_provision,
        rule_version=rule.rule_id,
        calculation_breakdown={
            "formula": "Max Withdrawable = Total EPF Balance - 25% Minimum Retained Balance",
            "total_epf_balance": float(total_bal),
            "ee_share": float(bal.ee_share),
            "er_epf_share": float(bal.er_epf_share),
            "max_withdrawable_pct": float(max_pct * Decimal("100")),
            "min_retention_pct": float(retention_pct * Decimal("100")),
            "service_months_completed": svc_months,
            "min_service_months_required": min_service,
            "previous_withdrawals_in_passbook": bal.previous_withdrawals_count,
            "sub_categories": sub_categories,
        },
        missing_information=missing_info,
        assumptions=[
            "Estimated using October 2025 simplified EPF partial withdrawal framework (25% minimum balance retention).",
            "Nov 2026 CBT proposal (10% retention) is NOT applied as it awaits Gazette notification.",
        ],
        warnings=list(service.warnings),
        source_references=[rule.source_url],
    )


def _eval_pre_2025(
    service: ServiceTimelineResult,
    bal: EpfBalanceSnapshot,
    as_of_date: date,
    decls: Dict[str, Any],
) -> CalculationResult:
    """Evaluate legacy pre-Oct 2025 Form 31 rules (Para 68J, 68K, 68B, 68HH)."""
    rules = {r.rule_id: r for r in get_operative_rules(as_of_date)}
    svc_months = service.total_epf_service_months
    total_bal = bal.total_epf_balance
    ee_bal = bal.ee_share
    wage = d2(decls.get("monthly_wage")) if decls.get("monthly_wage") else (bal.monthly_wage_estimate or Decimal("0.00"))

    sub_categories: List[Dict[str, Any]] = []
    max_eligible = Decimal("0.00")

    # 1. Illness (Para 68J) — min(6 * monthly_wage, ee_share) or ee_share if wage unavailable
    r_68j = rules.get("EPF_1952_PARA_68J_ILLNESS")
    if r_68j:
        amt_68j = min(ee_bal, wage * Decimal("6")) if wage > 0 else ee_bal
        sub_categories.append({
            "category": "Essential Needs — Illness (Para 68J)",
            "eligible": total_bal > 0 and ee_bal > 0,
            "max_amount": float(amt_68j),
            "remaining_count": None,
            "conditions": ["No minimum service required; up to 6 months basic+DA or EE share."],
        })
        max_eligible = max(max_eligible, amt_68j)

    # 2. Marriage / Education (Para 68K) — 7 years (84 months), 50% of EE share
    r_68k = rules.get("EPF_1952_PARA_68K_MARRIAGE_EDU")
    if r_68k:
        ok_68k = svc_months >= 84
        amt_68k = (ee_bal * Decimal("0.50")).quantize(TWO_PLACES) if ok_68k else Decimal("0.00")
        sub_categories.append({
            "category": "Essential Needs — Marriage / Education (Para 68K)",
            "eligible": ok_68k and ee_bal > 0,
            "max_amount": float(amt_68k),
            "remaining_count": max(0, 3 - int(decls.get("previous_marriage_withdrawals", 0)) - int(decls.get("previous_education_withdrawals", 0))),
            "conditions": [f"Minimum 84 months service required ({svc_months}m completed); 50% of EE share."],
        })
        max_eligible = max(max_eligible, amt_68k)

    # 3. Housing (Para 68B) — 5 years (60 months), up to 90% of total EPF or 36m wages
    r_68b = rules.get("EPF_1952_PARA_68B_HOUSING")
    if r_68b:
        ok_68b = svc_months >= 60 and int(decls.get("previous_housing_withdrawals", 0)) == 0
        cap_90 = (total_bal * Decimal("0.90")).quantize(TWO_PLACES)
        amt_68b = (min(cap_90, wage * Decimal("36")) if wage > 0 else cap_90) if ok_68b else Decimal("0.00")
        sub_categories.append({
            "category": "Housing Needs (Para 68B)",
            "eligible": ok_68b and total_bal > 0,
            "max_amount": float(amt_68b),
            "remaining_count": max(0, 1 - int(decls.get("previous_housing_withdrawals", 0))),
            "conditions": [f"Minimum 60 months service ({svc_months}m completed); once in lifetime."],
        })
        max_eligible = max(max_eligible, amt_68b)

    # 4. Unemployment > 1 month (Para 68HH) — 75% of total EPF
    r_68hh = rules.get("EPF_1952_PARA_68HH_UNEMPLOYMENT")
    if r_68hh:
        unemp_ok = (service.is_currently_employed is False) and (service.unemployment_months or 0) >= 1
        amt_68hh = (total_bal * Decimal("0.75")).quantize(TWO_PLACES) if unemp_ok else Decimal("0.00")
        sub_categories.append({
            "category": "Special Circumstances — Unemployment > 1 Month (Para 68HH)",
            "eligible": unemp_ok and total_bal > 0,
            "max_amount": float(amt_68hh),
            "remaining_count": 1 if unemp_ok else 0,
            "conditions": ["Requires > 1 month continuous unemployment; up to 75% of total EPF."],
        })
        max_eligible = max(max_eligible, amt_68hh)

    status = EligibilityStatus.ELIGIBLE if max_eligible > 0 else EligibilityStatus.NOT_ELIGIBLE
    return CalculationResult(
        category="PARTIAL_WITHDRAWAL",
        eligibility_status=status,
        eligible_amount=max_eligible,
        restricted_amount=(total_bal - max_eligible).quantize(TWO_PLACES),
        minimum_retained_amount=(total_bal - max_eligible).quantize(TWO_PLACES),
        earliest_eligibility_date=None,
        applicable_rule="EPF Scheme, 1952 — Para 68J, 68K, 68B, 68HH (Pre-Oct 2025 Rules)",
        rule_version="EPF_1952_LEGACY_PARTIAL",
        calculation_breakdown={
            "formula": "Category-specific legacy EPF Scheme 1952 limits",
            "total_epf_balance": float(total_bal),
            "ee_share": float(ee_bal),
            "er_epf_share": float(bal.er_epf_share),
            "estimated_monthly_wage": float(wage),
            "service_months_completed": svc_months,
            "sub_categories": sub_categories,
        },
        missing_information=[] if wage > 0 else ["Monthly basic+DA wage estimated from latest EE contribution (12%)."],
        assumptions=[f"Evaluated using pre-Oct 2025 historical rules effective on {as_of_date.isoformat()}."],
        warnings=list(service.warnings),
        source_references=["https://www.epfindia.gov.in/site_docs/PDFs/Downloads_PDFs/EPFScheme.pdf"],
    )


def calculate_partial_withdrawal(
    service: ServiceTimelineResult,
    bal: EpfBalanceSnapshot,
    as_of_date: date,
    member_declarations: Optional[Dict[str, Any]] = None,
) -> CalculationResult:
    decls = member_declarations or {}
    if as_of_date >= OCT_2025_EFFECTIVE_DATE:
        return _eval_post_2025(service, bal, as_of_date, decls)
    return _eval_pre_2025(service, bal, as_of_date, decls)
