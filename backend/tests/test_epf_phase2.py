"""Phase 2 unit tests: Partial Withdrawal (Form 31) & Full Settlement (Form 19)."""

from datetime import date
from decimal import Decimal
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.epf.epf_final_settlement import calculate_final_settlement
from app.epf.epf_partial_withdrawal import calculate_partial_withdrawal
from app.epf.epf_service_calculator import calculate_service_history
from app.epf.epf_withdrawal_rules import EligibilityStatus, compute_epf_balances


def _sample_entries(start="2020-01-01", end="2026-10-01", ee=10000, er=8000):
    return [
        {
            "member_id": "M1",
            "company_name": "Test Co",
            "transaction_date": start,
            "tx_type": "CONTRIBUTION",
            "particulars": "Cont",
            "ee_deposit": ee,
            "er_deposit": er,
            "eps_contribution": 1250,
            "ee_withdrawal": 0,
            "er_withdrawal": 0,
        },
        {
            "member_id": "M1",
            "company_name": "Test Co",
            "transaction_date": end,
            "tx_type": "CONTRIBUTION",
            "particulars": "Cont",
            "ee_deposit": ee,
            "er_deposit": er,
            "eps_contribution": 1250,
            "ee_withdrawal": 0,
            "er_withdrawal": 0,
        },
        {
            "member_id": "M1",
            "company_name": "Test Co",
            "transaction_date": "2026-03-31",
            "tx_type": "INTEREST",
            "particulars": "Int.",
            "ee_deposit": 1200,
            "er_deposit": 800,
            "eps_contribution": 0,
            "ee_withdrawal": 0,
            "er_withdrawal": 0,
        },
    ]


def test_partial_withdrawal_post_2025_25pct_retention():
    entries = _sample_entries()  # Total = 20,000 + 16,000 + 2,000 = 38,000
    as_of = date(2026, 12, 1)
    decls = {"is_currently_employed": True}
    svc = calculate_service_history(entries, as_of, decls)
    bal = compute_epf_balances(entries, as_of)
    res = calculate_partial_withdrawal(svc, bal, as_of, decls)

    assert res.eligibility_status == EligibilityStatus.ELIGIBLE
    assert res.rule_version == "EPF_2025_PARTIAL_SIMPLIFIED"
    # 75% of 38,000 = 28,500; 25% retained = 9,500
    assert res.eligible_amount == Decimal("28500.00")
    assert res.minimum_retained_amount == Decimal("9500.00")


def test_partial_withdrawal_short_service_ineligible_post_2025():
    entries = _sample_entries(start="2026-06-01", end="2026-11-01")  # 6 months < 12m
    as_of = date(2026, 12, 1)
    decls = {"is_currently_employed": True}
    svc = calculate_service_history(entries, as_of, decls)
    bal = compute_epf_balances(entries, as_of)
    res = calculate_partial_withdrawal(svc, bal, as_of, decls)

    assert res.eligibility_status == EligibilityStatus.NOT_ELIGIBLE
    assert res.eligible_amount == Decimal("0.00")
    assert res.earliest_eligibility_date == date(2027, 6, 1)


def test_final_settlement_employed_vs_waiting_period_amendment():
    entries = _sample_entries(start="2020-01-01", end="2025-01-01")
    bal = compute_epf_balances(entries, date(2026, 12, 1))

    # 1. Employed -> NOT_ELIGIBLE
    decls_emp = {"is_currently_employed": True}
    svc_emp = calculate_service_history(entries, date(2026, 12, 1), decls_emp)
    res_emp = calculate_final_settlement(svc_emp, bal, date(2026, 12, 1), decls_emp)
    assert res_emp.eligibility_status == EligibilityStatus.NOT_ELIGIBLE

    # 2. Resigned 2025-01-01, assessed 2025-04-01 (pre-Oct 2025 2-month rule -> ELIGIBLE)
    decls_unemp = {"is_currently_employed": False, "date_of_exit": "2025-01-01"}
    svc_pre = calculate_service_history(entries, date(2025, 4, 1), decls_unemp)
    bal_pre = compute_epf_balances(entries, date(2025, 4, 1))
    res_pre = calculate_final_settlement(svc_pre, bal_pre, date(2025, 4, 1), decls_unemp)
    assert res_pre.eligibility_status == EligibilityStatus.ELIGIBLE
    assert res_pre.rule_version == "EPF_1952_PARA_69_FINAL_SETTLEMENT"

    # 3. Resigned 2026-06-01, assessed 2026-12-01 (6m elapsed < 12m Oct 2025 rule -> NOT_ELIGIBLE, earliest 2027-06-01)
    decls_recent = {"is_currently_employed": False, "date_of_exit": "2026-06-01"}
    svc_post = calculate_service_history(entries, date(2026, 12, 1), decls_recent)
    res_post = calculate_final_settlement(svc_post, bal, date(2026, 12, 1), decls_recent)
    assert res_post.eligibility_status == EligibilityStatus.NOT_ELIGIBLE
    assert res_post.earliest_eligibility_date == date(2027, 6, 1)
    assert res_post.rule_version == "EPF_2025_FINAL_SETTLEMENT_12M"


def test_final_settlement_retirement_55_and_insufficient_data():
    entries = _sample_entries(start="2015-01-01", end="2026-10-01")
    as_of = date(2026, 12, 1)
    bal = compute_epf_balances(entries, as_of)

    # Age 56 and ceased employment -> immediate ELIGIBLE
    decls_ret = {"is_currently_employed": False, "date_of_exit": "2026-11-15", "date_of_birth": "1970-05-01"}
    svc_ret = calculate_service_history(entries, as_of, decls_ret)
    res_ret = calculate_final_settlement(svc_ret, bal, as_of, decls_ret)
    assert res_ret.eligibility_status == EligibilityStatus.ELIGIBLE

    # Unknown employment status (and last contrib > 90 days ago) -> INSUFFICIENT_DATA
    entries_old = _sample_entries(start="2015-01-01", end="2025-01-01")
    svc_unk = calculate_service_history(entries_old, as_of, {})
    res_unk = calculate_final_settlement(svc_unk, bal, as_of, {})
    assert res_unk.eligibility_status == EligibilityStatus.INSUFFICIENT_DATA
