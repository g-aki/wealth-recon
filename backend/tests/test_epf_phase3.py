"""Phase 3 unit tests: EPS Form 10C/10D, Tax Sec 192A, Death Claim & Engine."""

from datetime import date
from decimal import Decimal
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.epf.epf_eligibility_engine import evaluate_epf_eligibility
from app.epf.epf_tax_calculator import calculate_epf_tax
from app.epf.epf_service_calculator import calculate_service_history
from app.epf.epf_withdrawal_rules import EligibilityStatus


def _entries(start: str, end: str, eps=1250):
    return [
        {
            "member_id": "M1",
            "company_name": "Test Co",
            "transaction_date": start,
            "tx_type": "CONTRIBUTION",
            "particulars": "Cont",
            "ee_deposit": 1800,
            "er_deposit": 550,
            "eps_contribution": eps,
            "ee_withdrawal": 0,
            "er_withdrawal": 0,
        },
        {
            "member_id": "M1",
            "company_name": "Test Co",
            "transaction_date": end,
            "tx_type": "CONTRIBUTION",
            "particulars": "Cont",
            "ee_deposit": 1800,
            "er_deposit": 550,
            "eps_contribution": eps,
            "ee_withdrawal": 0,
            "er_withdrawal": 0,
        },
    ]


def test_eps_table_d_under_10_years_and_waiting_period():
    entries = _entries("2018-01-01", "2022-12-01")  # 60 months = 5 yrs
    # Unemployed since Dec 2022 -> by Dec 2026 = 48 months >= 36 months Oct 2025 rule
    res = evaluate_epf_eligibility(
        entries,
        as_of_date=date(2026, 12, 1),
        member_declarations={"is_currently_employed": False, "date_of_exit": "2022-12-01", "monthly_wage": 15000},
    )
    eps_c = res["cards"]["eps_withdrawal"]
    assert eps_c["eligibility_status"] == "ELIGIBLE"
    # Table D for 5 yrs = 5.02 * 15000 = 75300.00
    assert eps_c["eligible_amount"] == 75300.00


def test_eps_10_plus_years_pension_normal_and_early():
    entries = _entries("2015-01-01", "2026-11-01")  # 143 months >= 10 yrs
    # Age 58 -> Normal monthly pension ELIGIBLE; Form 10C NOT_ELIGIBLE
    res_58 = evaluate_epf_eligibility(
        entries,
        as_of_date=date(2026, 12, 1),
        member_declarations={"is_currently_employed": False, "date_of_exit": "2026-11-01", "date_of_birth": "1968-01-01", "monthly_wage": 15000},
    )
    assert res_58["cards"]["eps_withdrawal"]["eligibility_status"] == "NOT_ELIGIBLE"
    assert res_58["cards"]["eps_withdrawal"]["calculation_breakdown"]["scheme_certificate_eligible"] is True
    assert res_58["cards"]["eps_pension"]["eligibility_status"] == "ELIGIBLE"
    assert res_58["cards"]["eps_pension"]["eligible_amount"] > 2500.0

    # Age 53 -> Early reduced pension CONDITIONALLY_ELIGIBLE (5 * 4% = 20% reduction)
    res_53 = evaluate_epf_eligibility(
        entries,
        as_of_date=date(2026, 12, 1),
        member_declarations={"is_currently_employed": True, "date_of_birth": "1973-01-01", "monthly_wage": 15000},
    )
    assert res_53["cards"]["eps_pension"]["eligibility_status"] == "CONDITIONALLY_ELIGIBLE"


def test_tax_under_5_years_vs_over_5_years():
    entries_short = _entries("2024-01-01", "2026-11-01")  # 35 months < 60
    svc_short = calculate_service_history(entries_short, date(2026, 12, 1), {"is_currently_employed": True})

    tax_pan = calculate_epf_tax(svc_short, Decimal("100000.00"), date(2026, 12, 1), {"pan_available": True})
    assert tax_pan.calculation_breakdown["tax_status"] == "TAXABLE"
    assert tax_pan.eligible_amount == Decimal("10000.00")

    tax_nopan = calculate_epf_tax(svc_short, Decimal("100000.00"), date(2026, 12, 1), {"pan_available": False})
    assert tax_nopan.eligible_amount == Decimal("20000.00")

    entries_long = _entries("2020-01-01", "2026-11-01")  # 83 months >= 60
    svc_long = calculate_service_history(entries_long, date(2026, 12, 1), {"is_currently_employed": True})
    tax_exempt = calculate_epf_tax(svc_long, Decimal("100000.00"), date(2026, 12, 1), {"pan_available": True})
    assert tax_exempt.calculation_breakdown["tax_status"] == "EXEMPT"
    assert tax_exempt.eligible_amount == Decimal("0.00")


def test_death_claim_workflow():
    entries = _entries("2022-01-01", "2026-11-01")
    res = evaluate_epf_eligibility(
        entries,
        as_of_date=date(2026, 12, 1),
        member_declarations={"is_deceased": True},
    )
    assert res["cards"]["final_settlement"]["eligibility_status"] == "REQUIRES_LEGAL_REVIEW"
    assert res["cards"]["eps_withdrawal"]["eligibility_status"] == "REQUIRES_LEGAL_REVIEW"


def test_eps_withdrawal_completed_months_pib_june_2024_rule():
    from app.epf.eps_withdrawal import table_d_factor_for_completed_months

    # Official PIB June 2024 example (G.S.R. 326(E)): 2 yrs 5 mos (29 mos) at ₹15,000 => ₹36,000.00
    assert table_d_factor_for_completed_months(1) == Decimal("0.08")
    assert table_d_factor_for_completed_months(29) == Decimal("2.40")
    assert table_d_factor_for_completed_months(108) == Decimal("9.33")

    entries_29m = _entries("2020-01-01", "2022-05-01")  # 29 completed months
    res_29m = evaluate_epf_eligibility(
        entries_29m,
        as_of_date=date(2026, 12, 1),
        member_declarations={"is_currently_employed": False, "date_of_exit": "2022-05-01", "monthly_wage": 15000},
    )
    eps_29 = res_29m["cards"]["eps_withdrawal"]
    assert eps_29["eligibility_status"] == "ELIGIBLE"
    assert eps_29["eligible_amount"] == 36000.00
    assert eps_29["calculation_breakdown"]["table_d_basis"] == "COMPLETED_MONTHS_GSR_326E_2024"

    # Under 6 months (3 completed months): ELIGIBLE post-14 Jun 2024, NOT_ELIGIBLE pre-14 Jun 2024
    entries_3m = _entries("2022-01-01", "2022-03-01")
    res_3m_new = evaluate_epf_eligibility(
        entries_3m,
        as_of_date=date(2026, 12, 1),
        member_declarations={"is_currently_employed": False, "date_of_exit": "2022-03-01", "monthly_wage": 15000},
    )
    assert res_3m_new["cards"]["eps_withdrawal"]["eligibility_status"] == "ELIGIBLE"
    assert res_3m_new["cards"]["eps_withdrawal"]["eligible_amount"] > 0

    res_3m_old = evaluate_epf_eligibility(
        entries_3m,
        as_of_date=date(2023, 12, 1),
        member_declarations={"is_currently_employed": False, "date_of_exit": "2022-03-01", "monthly_wage": 15000},
    )
    assert res_3m_old["cards"]["eps_withdrawal"]["eligibility_status"] == "NOT_ELIGIBLE"
