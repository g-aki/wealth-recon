"""Phase 1 unit tests: EPF Regulatory Registry & Service History Calculator."""

from datetime import date
from decimal import Decimal
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.epf.epf_regulatory_registry import (
    RuleStatus,
    get_operative_rule,
    get_operative_rules,
    get_pending_amendments,
)
from app.epf.epf_service_calculator import calculate_service_history


def test_regulatory_registry_historical_vs_current():
    # Before Oct 2025 amendment -> 2-month waiting period rule applies
    r_2024 = get_operative_rule(date(2024, 6, 1), "FINAL_SETTLEMENT")
    assert r_2024 is not None
    assert r_2024.rule_id == "EPF_1952_PARA_69_FINAL_SETTLEMENT"
    assert r_2024.parameters["unemployment_waiting_months"] == 2

    # After Oct 2025 amendment -> 12-month waiting period rule applies
    r_2026 = get_operative_rule(date(2026, 12, 1), "FINAL_SETTLEMENT")
    assert r_2026 is not None
    assert r_2026.rule_id == "EPF_2025_FINAL_SETTLEMENT_12M"
    assert r_2026.parameters["unemployment_waiting_months"] == 12


def test_nov_2026_cbt_proposal_never_operative():
    operative_ids = {r.rule_id for r in get_operative_rules(date(2026, 12, 17))}
    assert "EPF_2026_CBT_PROPOSAL_10PCT_2M" not in operative_ids

    pending = get_pending_amendments()
    assert any(
        r.rule_id == "EPF_2026_CBT_PROPOSAL_10PCT_2M"
        and r.status == RuleStatus.BOARD_APPROVED_NOT_NOTIFIED
        for r in pending
    )


def test_service_history_deduplicates_overlaps_and_splits_eps_2014():
    entries = [
        # Employer A: Jan 2014 - Dec 2014 (12 months, EPS > 0)
        {
            "member_id": "EMP_A",
            "company_name": "Company A",
            "transaction_date": "2014-01-01",
            "tx_type": "CONTRIBUTION",
            "particulars": "Cont",
            "eps_contribution": 541,
        },
        {
            "member_id": "EMP_A",
            "company_name": "Company A",
            "transaction_date": "2014-12-01",
            "tx_type": "CONTRIBUTION",
            "particulars": "Cont",
            "eps_contribution": 1250,
        },
        # Employer B overlaps Dec 2014 - Nov 2015 (12 months, transferred from EMP_A)
        {
            "member_id": "EMP_B",
            "company_name": "Company B",
            "transaction_date": "2014-12-01",
            "tx_type": "CONTRIBUTION",
            "particulars": "Cont",
            "eps_contribution": 1250,
        },
        {
            "member_id": "EMP_B",
            "company_name": "Company B",
            "transaction_date": "2015-11-01",
            "tx_type": "CONTRIBUTION",
            "particulars": "Cont",
            "eps_contribution": 1250,
        },
        {
            "member_id": "EMP_B",
            "company_name": "Company B",
            "transaction_date": "2015-03-01",
            "tx_type": "TRANSFER_IN",
            "particulars": "TRANSFER IN (Old Member Id- :EMP_A )",
            "eps_contribution": 0,
        },
    ]

    res = calculate_service_history(
        entries,
        as_of_date=date(2015, 11, 15),
        member_declarations={"is_currently_employed": True},
    )
    # Jan 2014 to Nov 2015 merged = 23 months (not 12 + 12 = 24!)
    assert res.total_epf_service_months == 23
    assert res.total_eps_service_months == 23
    # Pre-Sep 2014 = Jan..Aug 2014 = 8 months; Post-Sep 2014 = Sep 2014..Nov 2015 = 15 months
    assert res.eps_pre_2014_months == 8
    assert res.eps_post_2014_months == 15
    assert res.continuous_service_for_tax_months == 23
    assert res.total_epf_service_years == Decimal("1.92")
