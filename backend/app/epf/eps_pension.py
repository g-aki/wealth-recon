"""Form 10D EPS Monthly Pension Calculator (Normal at 58, Early 50-57, Deferred)."""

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


def calculate_eps_pension(
    service: ServiceTimelineResult,
    bal: EpfBalanceSnapshot,
    as_of_date: date,
    member_declarations: Optional[Dict[str, Any]] = None,
) -> CalculationResult:
    decls = member_declarations or {}
    rule = get_operative_rule(as_of_date, "EPS_PENSION")
    assert rule is not None

    eps_months = service.total_eps_service_months
    eps_years_exact = Decimal(eps_months) / Decimal(12)
    # Add 2-year bonus weightage if pensionable service >= 20 years
    pensionable_years = eps_years_exact + (Decimal(2) if eps_months >= 240 else Decimal(0))

    raw_wage = d2(decls.get("monthly_wage")) if decls.get("monthly_wage") else (bal.monthly_wage_estimate or Decimal("15000.00"))
    pensionable_salary = min(raw_wage, Decimal("15000.00"))
    base_monthly = ((pensionable_salary * pensionable_years) / Decimal(70)).quantize(TWO_PLACES, rounding=ROUND_HALF_UP)
    if eps_months >= 120:
        base_monthly = max(base_monthly, Decimal("1000.00"))

    dob = _to_date(decls.get("date_of_birth"))
    missing_info: List[str] = []
    if dob is None:
        missing_info.append("Date of birth required to determine pension commencement date (age 50 early / age 58 normal).")

    if eps_months < 120:
        return CalculationResult(
            category="EPS_PENSION",
            eligibility_status=EligibilityStatus.NOT_ELIGIBLE,
            eligible_amount=Decimal("0.00"),
            restricted_amount=Decimal("0.00"),
            minimum_retained_amount=Decimal("0.00"),
            earliest_eligibility_date=None,
            applicable_rule=rule.legal_provision,
            rule_version=rule.rule_id,
            calculation_breakdown={
                "is_monthly_pension": True,
                "reason": f"Requires >= 10 years (120 months) of EPS pensionable service; currently {eps_months} months.",
                "eps_service_months": eps_months,
                "projected_monthly_at_10yrs": float(((pensionable_salary * Decimal(10)) / Decimal(70)).quantize(TWO_PLACES)),
            },
            missing_information=missing_info,
            source_references=[rule.source_url],
        )

    if dob is None:
        return CalculationResult(
            category="EPS_PENSION",
            eligibility_status=EligibilityStatus.INSUFFICIENT_DATA,
            eligible_amount=base_monthly,
            restricted_amount=Decimal("0.00"),
            minimum_retained_amount=Decimal("0.00"),
            earliest_eligibility_date=None,
            applicable_rule=rule.legal_provision,
            rule_version=rule.rule_id,
            calculation_breakdown={
                "is_monthly_pension": True,
                "reason": "10+ years EPS service met, but Date of Birth is required to determine age-based pension commencement.",
                "estimated_normal_monthly_pension": float(base_monthly),
                "eps_service_months": eps_months,
                "pensionable_salary": float(pensionable_salary),
            },
            missing_information=missing_info,
            source_references=[rule.source_url],
        )

    age = as_of_date.year - dob.year - ((as_of_date.month, as_of_date.day) < (dob.month, dob.day))
    try:
        normal_date = date(dob.year + 58, dob.month, dob.day)
    except ValueError:
        normal_date = date(dob.year + 58, 2, 28)
    try:
        early_date = date(dob.year + 50, dob.month, dob.day)
    except ValueError:
        early_date = date(dob.year + 50, 2, 28)

    if age >= 58:
        return CalculationResult(
            category="EPS_PENSION",
            eligibility_status=EligibilityStatus.ELIGIBLE,
            eligible_amount=base_monthly,
            restricted_amount=Decimal("0.00"),
            minimum_retained_amount=Decimal("0.00"),
            earliest_eligibility_date=normal_date,
            applicable_rule=rule.legal_provision,
            rule_version=rule.rule_id,
            calculation_breakdown={
                "is_monthly_pension": True,
                "pension_type": "Normal Superannuation Pension (Age 58+)",
                "formula": "(Pensionable Salary × Pensionable Service Years) / 70 (min ₹1,000/mo)",
                "estimated_monthly_pension": float(base_monthly),
                "pensionable_salary": float(pensionable_salary),
                "pensionable_years": float(pensionable_years.quantize(TWO_PLACES)),
                "eps_service_months": eps_months,
            },
            missing_information=missing_info,
            assumptions=["Monthly pension is separate from lump-sum EPF balance and not added to withdrawable EPF corpus."],
            source_references=[rule.source_url],
        )

    if 50 <= age < 58:
        years_early = 58 - age
        reduction_factor = Decimal("1.00") - (Decimal("0.04") * Decimal(years_early))
        early_monthly = max(Decimal("1000.00"), (base_monthly * reduction_factor).quantize(TWO_PLACES, rounding=ROUND_HALF_UP))
        return CalculationResult(
            category="EPS_PENSION",
            eligibility_status=EligibilityStatus.CONDITIONALLY_ELIGIBLE,
            eligible_amount=early_monthly,
            restricted_amount=Decimal("0.00"),
            minimum_retained_amount=Decimal("0.00"),
            earliest_eligibility_date=as_of_date,
            applicable_rule=rule.legal_provision,
            rule_version=rule.rule_id,
            calculation_breakdown={
                "is_monthly_pension": True,
                "pension_type": f"Early Reduced Pension (Age {age}: {years_early * 4}% reduction vs Age 58)",
                "estimated_early_monthly_pension": float(early_monthly),
                "estimated_normal_monthly_pension_at_58": float(base_monthly),
                "normal_commencement_date": normal_date.isoformat(),
                "eps_service_months": eps_months,
            },
            missing_information=missing_info,
            assumptions=["Early pension applies only if member has ceased employment; deferred pension at 58 avoids the 4%/yr reduction."],
            source_references=[rule.source_url],
        )

    return CalculationResult(
        category="EPS_PENSION",
        eligibility_status=EligibilityStatus.NOT_ELIGIBLE,
        eligible_amount=Decimal("0.00"),
        restricted_amount=Decimal("0.00"),
        minimum_retained_amount=Decimal("0.00"),
        earliest_eligibility_date=early_date,
        applicable_rule=rule.legal_provision,
        rule_version=rule.rule_id,
        calculation_breakdown={
            "is_monthly_pension": True,
            "reason": f"Member age is {age} (< 50). Early pension starts at age 50 ({early_date.isoformat()}); normal pension at age 58 ({normal_date.isoformat()}).",
            "projected_normal_monthly_pension": float(base_monthly),
            "normal_commencement_date": normal_date.isoformat(),
            "eps_service_months": eps_months,
        },
        missing_information=missing_info,
        source_references=[rule.source_url],
    )
