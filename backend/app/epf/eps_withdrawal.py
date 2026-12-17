"""Form 10C EPS Withdrawal Benefit & Scheme Certificate Calculator (EPS 1995 Table D)."""

from __future__ import annotations

from datetime import date
from decimal import Decimal, ROUND_HALF_UP
from typing import Any, Dict, List, Optional

from app.epf.epf_regulatory_registry import get_operative_rule
from app.epf.epf_service_calculator import ServiceTimelineResult, _to_date
from app.epf.epf_withdrawal_rules import (
    CalculationResult,
    EligibilityStatus,
    EpfBalanceSnapshot,
    TWO_PLACES,
    add_months,
    d2,
)


# Official EPS 1995 Table D factors by completed years of eligible service (1..9 years)
EPS_TABLE_D: Dict[int, Decimal] = {
    1: Decimal("1.02"),
    2: Decimal("1.99"),
    3: Decimal("2.98"),
    4: Decimal("3.99"),
    5: Decimal("5.02"),
    6: Decimal("6.07"),
    7: Decimal("7.13"),
    8: Decimal("8.22"),
    9: Decimal("9.33"),
}

OCT_2025_EFFECTIVE_DATE = date(2025, 10, 13)


def _rounded_eps_years(months: int) -> int:
    if months < 6:
        return 0
    years = months // 12
    rem = months % 12
    if rem >= 6:
        years += 1
    return max(1, min(9, years))


def calculate_eps_withdrawal(
    service: ServiceTimelineResult,
    bal: EpfBalanceSnapshot,
    as_of_date: date,
    member_declarations: Optional[Dict[str, Any]] = None,
) -> CalculationResult:
    decls = member_declarations or {}
    rule = get_operative_rule(as_of_date, "EPS_WITHDRAWAL")
    assert rule is not None

    eps_months = service.total_eps_service_months
    waiting_months = 36 if as_of_date >= OCT_2025_EFFECTIVE_DATE else 2

    dob = _to_date(decls.get("date_of_birth"))
    age = (
        as_of_date.year - dob.year - ((as_of_date.month, as_of_date.day) < (dob.month, dob.day))
        if dob
        else None
    )

    missing_info: List[str] = []
    if dob is None:
        missing_info.append("Date of birth not provided (needed for age-58 EPS rule).")

    if decls.get("is_deceased"):
        return CalculationResult(
            category="EPS_WITHDRAWAL",
            eligibility_status=EligibilityStatus.REQUIRES_LEGAL_REVIEW,
            eligible_amount=Decimal("0.00"),
            restricted_amount=Decimal("0.00"),
            minimum_retained_amount=Decimal("0.00"),
            earliest_eligibility_date=as_of_date,
            applicable_rule="EPS 1995 — Para 16 (Family / Widow / Children Pension on Death)",
            rule_version=rule.rule_id,
            calculation_breakdown={
                "reason": "Deceased member's EPS entitlement is evaluated for monthly family pension under Para 16, not Form 10C.",
                "eps_service_months": eps_months,
            },
            missing_information=missing_info,
            source_references=[rule.source_url],
        )

    # >= 10 years (120 months) -> cannot withdraw lump-sum; eligible for Scheme Certificate / Pension
    if eps_months >= 120:
        return CalculationResult(
            category="EPS_WITHDRAWAL",
            eligibility_status=EligibilityStatus.NOT_ELIGIBLE,
            eligible_amount=Decimal("0.00"),
            restricted_amount=Decimal("0.00"),
            minimum_retained_amount=Decimal("0.00"),
            earliest_eligibility_date=None,
            applicable_rule=rule.legal_provision,
            rule_version=rule.rule_id,
            calculation_breakdown={
                "reason": f"EPS pensionable service is {eps_months} months (>= 10 years). Lump-sum Form 10C withdrawal is not allowed; apply for Scheme Certificate or Form 10D Monthly Pension.",
                "scheme_certificate_eligible": True,
                "eps_service_months": eps_months,
                "eps_pre_2014_months": service.eps_pre_2014_months,
                "eps_post_2014_months": service.eps_post_2014_months,
            },
            missing_information=missing_info,
            source_references=[rule.source_url],
        )

    # < 6 months -> ineligible
    if eps_months < 6:
        return CalculationResult(
            category="EPS_WITHDRAWAL",
            eligibility_status=EligibilityStatus.NOT_ELIGIBLE,
            eligible_amount=Decimal("0.00"),
            restricted_amount=Decimal("0.00"),
            minimum_retained_amount=Decimal("0.00"),
            earliest_eligibility_date=None,
            applicable_rule=rule.legal_provision,
            rule_version=rule.rule_id,
            calculation_breakdown={
                "reason": f"EPS pensionable service is {eps_months} months (< 6 months minimum).",
                "scheme_certificate_eligible": False,
                "eps_service_months": eps_months,
            },
            missing_information=missing_info,
            source_references=[rule.source_url],
        )

    # Compute Table D withdrawal benefit estimate (separate from employer EPS contribution sum)
    rounded_yrs = _rounded_eps_years(eps_months)
    factor = EPS_TABLE_D[rounded_yrs]
    # Pensionable wage capped at 15,000 post-Sep 2014 and 6,500 pre-Sep 2014
    raw_wage = d2(decls.get("monthly_wage")) if decls.get("monthly_wage") else (bal.monthly_wage_estimate or Decimal("15000.00"))
    pre_m = service.eps_pre_2014_months
    post_m = service.eps_post_2014_months
    if pre_m > 0 and post_m > 0:
        w_pre = min(raw_wage, Decimal("6500.00"))
        w_post = min(raw_wage, Decimal("15000.00"))
        pensionable_wage = ((w_pre * Decimal(pre_m) + w_post * Decimal(post_m)) / Decimal(pre_m + post_m)).quantize(TWO_PLACES, rounding=ROUND_HALF_UP)
    elif pre_m > 0:
        pensionable_wage = min(raw_wage, Decimal("6500.00"))
    else:
        pensionable_wage = min(raw_wage, Decimal("15000.00"))

    table_d_benefit = (pensionable_wage * factor).quantize(TWO_PLACES, rounding=ROUND_HALF_UP)

    if service.is_currently_employed is True:
        return CalculationResult(
            category="EPS_WITHDRAWAL",
            eligibility_status=EligibilityStatus.NOT_ELIGIBLE,
            eligible_amount=Decimal("0.00"),
            restricted_amount=table_d_benefit,
            minimum_retained_amount=Decimal("0.00"),
            earliest_eligibility_date=None,
            applicable_rule=rule.legal_provision,
            rule_version=rule.rule_id,
            calculation_breakdown={
                "reason": "Currently employed; EPS Form 10C withdrawal benefit applies only after ceasing employment.",
                "estimated_table_d_benefit": float(table_d_benefit),
                "table_d_factor": float(factor),
                "rounded_eps_years": rounded_yrs,
                "pensionable_wage_used": float(pensionable_wage),
                "scheme_certificate_eligible": True,
                "eps_service_months": eps_months,
            },
            missing_information=missing_info,
            source_references=[rule.source_url],
        )

    if service.is_currently_employed is None or not service.last_exit_date:
        missing_info.append("Employment status and Date of Exit required for Form 10C waiting period.")
        return CalculationResult(
            category="EPS_WITHDRAWAL",
            eligibility_status=EligibilityStatus.INSUFFICIENT_DATA,
            eligible_amount=Decimal("0.00"),
            restricted_amount=table_d_benefit,
            minimum_retained_amount=Decimal("0.00"),
            earliest_eligibility_date=None,
            applicable_rule=rule.legal_provision,
            rule_version=rule.rule_id,
            calculation_breakdown={
                "reason": "Cannot verify EPS waiting period without employment status and Date of Exit.",
                "estimated_table_d_benefit": float(table_d_benefit),
                "table_d_factor": float(factor),
                "rounded_eps_years": rounded_yrs,
                "pensionable_wage_used": float(pensionable_wage),
                "scheme_certificate_eligible": True,
                "eps_service_months": eps_months,
            },
            missing_information=missing_info,
            source_references=[rule.source_url],
        )

    earliest = add_months(service.last_exit_date, waiting_months)
    if (age is not None and age >= 58) or as_of_date >= earliest:
        return CalculationResult(
            category="EPS_WITHDRAWAL",
            eligibility_status=EligibilityStatus.ELIGIBLE,
            eligible_amount=table_d_benefit,
            restricted_amount=Decimal("0.00"),
            minimum_retained_amount=Decimal("0.00"),
            earliest_eligibility_date=as_of_date if (age is not None and age >= 58) else earliest,
            applicable_rule=rule.legal_provision,
            rule_version=rule.rule_id,
            calculation_breakdown={
                "reason": "Eligible for Form 10C EPS Withdrawal Benefit using EPS Table D.",
                "formula": "Withdrawal Benefit = Pensionable Wage × Table D Factor",
                "estimated_table_d_benefit": float(table_d_benefit),
                "table_d_factor": float(factor),
                "rounded_eps_years": rounded_yrs,
                "pensionable_wage_used": float(pensionable_wage),
                "scheme_certificate_eligible": True,
                "eps_service_months": eps_months,
                "waiting_period_months": waiting_months,
            },
            missing_information=missing_info,
            assumptions=[
                "Calculated using EPS 1995 Table D factor (not a simple sum of employer EPS contributions).",
                "EPS withdrawal is kept strictly separate from EPF corpus.",
            ],
            source_references=[rule.source_url],
        )

    return CalculationResult(
        category="EPS_WITHDRAWAL",
        eligibility_status=EligibilityStatus.NOT_ELIGIBLE,
        eligible_amount=Decimal("0.00"),
        restricted_amount=table_d_benefit,
        minimum_retained_amount=Decimal("0.00"),
        earliest_eligibility_date=earliest,
        applicable_rule=rule.legal_provision,
        rule_version=rule.rule_id,
        calculation_breakdown={
            "reason": f"In EPS waiting period ({waiting_months} months from exit {service.last_exit_date.isoformat()}). Scheme Certificate may be obtained instead.",
            "estimated_table_d_benefit": float(table_d_benefit),
            "table_d_factor": float(factor),
            "rounded_eps_years": rounded_yrs,
            "pensionable_wage_used": float(pensionable_wage),
            "scheme_certificate_eligible": True,
            "eps_service_months": eps_months,
            "waiting_period_months": waiting_months,
        },
        missing_information=missing_info,
        source_references=[rule.source_url],
    )
