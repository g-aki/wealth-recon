"""Form 19 Full EPF Settlement Eligibility & Amount Calculator."""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from typing import Any, Dict, List, Optional

from app.epf.epf_regulatory_registry import get_operative_rule, get_pending_amendments
from app.epf.epf_service_calculator import ServiceTimelineResult, _to_date
from app.epf.epf_withdrawal_rules import (
    CalculationResult,
    EligibilityStatus,
    EpfBalanceSnapshot,
    add_months,
)


def _age_on(dob: date, as_of: date) -> int:
    return as_of.year - dob.year - ((as_of.month, as_of.day) < (dob.month, dob.day))


def calculate_final_settlement(
    service: ServiceTimelineResult,
    bal: EpfBalanceSnapshot,
    as_of_date: date,
    member_declarations: Optional[Dict[str, Any]] = None,
) -> CalculationResult:
    decls = member_declarations or {}
    rule = get_operative_rule(as_of_date, "FINAL_SETTLEMENT")
    assert rule is not None

    waiting_months = int(rule.parameters["unemployment_waiting_months"])
    retirement_age = int(rule.parameters["retirement_age"])
    total_bal = bal.total_epf_balance

    missing_info: List[str] = []
    warnings: List[str] = list(service.warnings)
    assumptions: List[str] = [
        "EPS pension balance is excluded and evaluated separately under Form 10C / Form 10D.",
    ]

    pending_cbt = [
        p for p in get_pending_amendments() if p.rule_id == "EPF_2026_CBT_PROPOSAL_10PCT_2M"
    ]
    if pending_cbt:
        warnings.append(
            "Note: Nov 2026 CBT approved reducing final settlement waiting period from 12 months to 2 months, "
            "but it is NOT applied here until officially Gazette-notified."
        )

    dob = _to_date(decls.get("date_of_birth"))
    age = _age_on(dob, as_of_date) if dob else None
    if dob is None:
        missing_info.append("Date of birth not provided (needed to evaluate age-55 retirement eligibility).")

    # Death-related claims follow a separate beneficiary workflow
    if decls.get("is_deceased"):
        return CalculationResult(
            category="FINAL_SETTLEMENT",
            eligibility_status=EligibilityStatus.REQUIRES_LEGAL_REVIEW,
            eligible_amount=total_bal,
            restricted_amount=Decimal("0.00"),
            minimum_retained_amount=Decimal("0.00"),
            earliest_eligibility_date=as_of_date,
            applicable_rule="EPF Scheme, 1952 — Para 70 (Death of Member / Beneficiary Claim)",
            rule_version=rule.rule_id,
            calculation_breakdown={
                "reason": "Deceased member claims bypass unemployment waiting periods; payable to nominee/legal heirs.",
                "ee_share": float(bal.ee_share),
                "er_epf_share": float(bal.er_epf_share),
                "interest_earned": float(bal.interest_earned),
                "total_epf_balance": float(total_bal),
            },
            missing_information=missing_info,
            assumptions=assumptions,
            warnings=warnings,
            source_references=[rule.source_url],
        )

    # Permanent migration abroad or permanent total incapacity
    if decls.get("permanent_migration_or_incapacity"):
        return CalculationResult(
            category="FINAL_SETTLEMENT",
            eligibility_status=EligibilityStatus.ELIGIBLE if total_bal > 0 else EligibilityStatus.NOT_ELIGIBLE,
            eligible_amount=total_bal,
            restricted_amount=Decimal("0.00"),
            minimum_retained_amount=Decimal("0.00"),
            earliest_eligibility_date=as_of_date,
            applicable_rule=rule.legal_provision,
            rule_version=rule.rule_id,
            calculation_breakdown={
                "reason": "Eligible for immediate full EPF settlement due to permanent migration / incapacity.",
                "ee_share": float(bal.ee_share),
                "er_epf_share": float(bal.er_epf_share),
                "interest_earned": float(bal.interest_earned),
                "total_epf_balance": float(total_bal),
                "waiting_period_months": 0,
            },
            missing_information=missing_info,
            assumptions=assumptions,
            warnings=warnings,
            source_references=[rule.source_url],
        )

    # Retirement at 55+ (when ceased employment)
    if age is not None and age >= retirement_age and service.is_currently_employed is False:
        return CalculationResult(
            category="FINAL_SETTLEMENT",
            eligibility_status=EligibilityStatus.ELIGIBLE if total_bal > 0 else EligibilityStatus.NOT_ELIGIBLE,
            eligible_amount=total_bal,
            restricted_amount=Decimal("0.00"),
            minimum_retained_amount=Decimal("0.00"),
            earliest_eligibility_date=as_of_date,
            applicable_rule=rule.legal_provision,
            rule_version=rule.rule_id,
            calculation_breakdown={
                "reason": f"Eligible for full settlement on retirement (age {age} >= {retirement_age}).",
                "ee_share": float(bal.ee_share),
                "er_epf_share": float(bal.er_epf_share),
                "interest_earned": float(bal.interest_earned),
                "total_epf_balance": float(total_bal),
                "waiting_period_months": 0,
            },
            missing_information=missing_info,
            assumptions=assumptions,
            warnings=warnings,
            source_references=[rule.source_url],
        )

    # Currently employed -> not eligible for Form 19
    if service.is_currently_employed is True:
        return CalculationResult(
            category="FINAL_SETTLEMENT",
            eligibility_status=EligibilityStatus.NOT_ELIGIBLE,
            eligible_amount=Decimal("0.00"),
            restricted_amount=total_bal,
            minimum_retained_amount=total_bal,
            earliest_eligibility_date=None,
            applicable_rule=rule.legal_provision,
            rule_version=rule.rule_id,
            calculation_breakdown={
                "reason": "Member is currently employed in an EPFO-covered establishment. Full settlement (Form 19) is not permitted while employed.",
                "total_epf_balance": float(total_bal),
                "waiting_period_months": waiting_months,
            },
            missing_information=missing_info,
            assumptions=assumptions,
            warnings=warnings,
            source_references=[rule.source_url],
        )

    if service.is_currently_employed is None:
        missing_info.append("Current employment status (employed vs unemployed) and Date of Exit required for Form 19.")
        return CalculationResult(
            category="FINAL_SETTLEMENT",
            eligibility_status=EligibilityStatus.INSUFFICIENT_DATA,
            eligible_amount=Decimal("0.00"),
            restricted_amount=total_bal,
            minimum_retained_amount=total_bal,
            earliest_eligibility_date=None,
            applicable_rule=rule.legal_provision,
            rule_version=rule.rule_id,
            calculation_breakdown={
                "reason": "Cannot determine Form 19 eligibility without confirming employment status and Date of Exit.",
                "total_epf_balance": float(total_bal),
                "waiting_period_months": waiting_months,
            },
            missing_information=missing_info,
            assumptions=assumptions,
            warnings=warnings,
            source_references=[rule.source_url],
        )

    # Unemployed: check if joined another EPFO establishment
    if decls.get("joined_another_epfo"):
        return CalculationResult(
            category="FINAL_SETTLEMENT",
            eligibility_status=EligibilityStatus.NOT_ELIGIBLE,
            eligible_amount=Decimal("0.00"),
            restricted_amount=total_bal,
            minimum_retained_amount=total_bal,
            earliest_eligibility_date=None,
            applicable_rule=rule.legal_provision,
            rule_version=rule.rule_id,
            calculation_breakdown={
                "reason": "Member has joined another EPFO-covered employer; PF must be transferred (Form 13) rather than settled.",
                "total_epf_balance": float(total_bal),
                "waiting_period_months": waiting_months,
            },
            missing_information=missing_info,
            assumptions=assumptions,
            warnings=warnings,
            source_references=[rule.source_url],
        )

    last_exit = service.last_exit_date
    if not last_exit:
        missing_info.append("Date of Exit from last employer is required to evaluate the unemployment waiting period.")
        return CalculationResult(
            category="FINAL_SETTLEMENT",
            eligibility_status=EligibilityStatus.INSUFFICIENT_DATA,
            eligible_amount=Decimal("0.00"),
            restricted_amount=total_bal,
            minimum_retained_amount=total_bal,
            earliest_eligibility_date=None,
            applicable_rule=rule.legal_provision,
            rule_version=rule.rule_id,
            calculation_breakdown={
                "reason": "Date of Exit missing; cannot verify waiting period.",
                "total_epf_balance": float(total_bal),
                "waiting_period_months": waiting_months,
            },
            missing_information=missing_info,
            assumptions=assumptions,
            warnings=warnings,
            source_references=[rule.source_url],
        )

    earliest = add_months(last_exit, waiting_months)
    unemp_m = service.unemployment_months or 0
    if as_of_date >= earliest:
        return CalculationResult(
            category="FINAL_SETTLEMENT",
            eligibility_status=EligibilityStatus.ELIGIBLE if total_bal > 0 else EligibilityStatus.NOT_ELIGIBLE,
            eligible_amount=total_bal,
            restricted_amount=Decimal("0.00"),
            minimum_retained_amount=Decimal("0.00"),
            earliest_eligibility_date=earliest,
            applicable_rule=rule.legal_provision,
            rule_version=rule.rule_id,
            calculation_breakdown={
                "reason": f"Continuous unemployment ({unemp_m} months) satisfies the {waiting_months}-month waiting period.",
                "ee_share": float(bal.ee_share),
                "er_epf_share": float(bal.er_epf_share),
                "interest_earned": float(bal.interest_earned),
                "total_epf_balance": float(total_bal),
                "last_exit_date": last_exit.isoformat(),
                "waiting_period_months": waiting_months,
            },
            missing_information=missing_info,
            assumptions=assumptions,
            warnings=warnings,
            source_references=[rule.source_url],
        )

    return CalculationResult(
        category="FINAL_SETTLEMENT",
        eligibility_status=EligibilityStatus.NOT_ELIGIBLE,
        eligible_amount=Decimal("0.00"),
        restricted_amount=total_bal,
        minimum_retained_amount=total_bal,
        earliest_eligibility_date=earliest,
        applicable_rule=rule.legal_provision,
        rule_version=rule.rule_id,
        calculation_breakdown={
            "reason": f"In waiting period: {unemp_m} of {waiting_months} months elapsed since exit ({last_exit.isoformat()}).",
            "total_epf_balance": float(total_bal),
            "last_exit_date": last_exit.isoformat(),
            "waiting_period_months": waiting_months,
        },
        missing_information=missing_info,
        assumptions=assumptions,
        warnings=warnings,
        source_references=[rule.source_url],
    )
