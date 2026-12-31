"""Unit tests for Tier 3 P1/P2 silent bug and edge-case fixes."""

from datetime import date
from decimal import Decimal
from pathlib import Path
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.data_quality import get_data_completeness_summary  # noqa: E402
from app.epf.epf_eligibility_engine import evaluate_epf_eligibility  # noqa: E402
from app.epf.epf_regulatory_registry import get_operative_rule  # noqa: E402
from app.intelligence import save_allocation_targets  # noqa: E402
from app.parsers.cams_parser import _normalize_tx_type  # noqa: E402
from app.parsers.us_stocks_parser import UsRsuLotParser  # noqa: E402
from app.planning import compute_goal_projection  # noqa: E402
from app.salary.reconciliation import _narration_matches_employer  # noqa: E402
from app.wealth_history import build_monthly_net_worth_series  # noqa: E402


def test_eps_pension_handles_feb_29_leap_day_birthday():
    entries = [
        {
            "member_id": "M1",
            "company_name": "Test Co",
            "transaction_date": "2015-01-01",
            "tx_type": "CONTRIBUTION",
            "particulars": "Cont",
            "ee_deposit": 1800,
            "er_deposit": 550,
            "eps_contribution": 1250,
            "ee_withdrawal": 0,
            "er_withdrawal": 0,
        },
        {
            "member_id": "M1",
            "company_name": "Test Co",
            "transaction_date": "2026-11-01",
            "tx_type": "CONTRIBUTION",
            "particulars": "Cont",
            "ee_deposit": 1800,
            "er_deposit": 550,
            "eps_contribution": 1250,
            "ee_withdrawal": 0,
            "er_withdrawal": 0,
        },
    ]
    res = evaluate_epf_eligibility(
        entries,
        as_of_date=date(2026, 12, 1),
        member_declarations={
            "is_currently_employed": False,
            "date_of_exit": "2026-11-01",
            "date_of_birth": "1968-02-29",
            "monthly_wage": 15000,
        },
    )
    pen = res["cards"]["eps_pension"]
    assert pen["eligibility_status"] == "ELIGIBLE"
    assert pen["earliest_eligibility_date"] == "2026-02-28"


def test_planning_accepts_explicit_zero_pct_inputs():
    proj = compute_goal_projection(
        {
            "target_date": "2028-12-01",
            "target_amount": 100000.0,
            "inflation_pct": 0.0,
            "expected_return_pct": 0.0,
            "allocated_corpus": 50000.0,
            "monthly_contribution": 0.0,
            "annual_step_up_pct": 0.0,
        },
        ref=date(2026, 12, 1),
    )
    assert proj["inflation_adjusted_target"] == 100000.0
    assert proj["projected_base"] == 50000.0
    assert proj["shortfall_base"] == 50000.0


def test_data_completeness_reports_not_scanned_before_first_scan():
    class _FakeCur:
        def __init__(self, rows=None, single=None):
            self._rows = rows or []
            self._single = single

        def fetchall(self):
            return self._rows

        def fetchone(self):
            return self._single

    class _EmptyConn:
        def execute(self, sql, _params=None):
            q = sql.upper()
            if "DATA_QUALITY_ISSUES" in q:
                return _FakeCur(rows=[])
            return _FakeCur(single={"cnt": 0})

    res = get_data_completeness_summary(_EmptyConn(), user_id=1)
    assert res["completeness_status"] == "NOT_SCANNED"
    assert res["has_scanned"] is False


def test_save_allocation_targets_replaces_set_and_rejects_negatives():
    executed = []

    class _FakeRawCur:
        def execute(self, sql, params=None):
            executed.append((" ".join(sql.split()), params))

    class _FakeRawConn:
        def cursor(self):
            return _FakeRawCur()

    class _FakeConn:
        _conn = _FakeRawConn()

    with pytest.raises(ValueError, match="negative"):
        save_allocation_targets(_FakeConn(), 1, {"Indian Equity": 110.0, "Gold": -10.0})
    assert executed == []

    with pytest.raises(ValueError, match="At least one"):
        save_allocation_targets(_FakeConn(), 1, {})

    saved = save_allocation_targets(_FakeConn(), 1, {"Indian Equity": 70.0, "Gold": 30.0})
    assert saved == {"Indian Equity": 70.0, "Gold": 30.0}
    assert executed[0][0] == "DELETE FROM allocation_targets WHERE user_id = %s"
    assert executed[0][1] == (1,)
    assert len(executed) == 3


def test_rsu_parser_never_guesses_ticker_from_filename(tmp_path: Path):
    f = tmp_path / "RSU_lots.csv"
    f.write_text(
        "Date acquired,Quantity,Cost basis,Cost basis/share,Market value,Gain/loss,C7,C8,Grant date,Share source,Holding period\n"
        "03/01/2025,5,500.00,100.00,600.00,100.00,,,03/01/2024,RSU,Long Term\n",
        encoding="utf-8",
    )
    parsed = UsRsuLotParser().parse(f)
    assert parsed.us_lots[0]["symbol"] == "UNKNOWN_SYMBOL"
    assert parsed.warnings


def test_cams_tx_type_normalization_and_reversals():
    assert _normalize_tx_type("Systematic Investment", Decimal("5000")) == "BUY"
    assert _normalize_tx_type("Sys. Investment", Decimal("5000")) == "BUY"
    assert _normalize_tx_type("Switch-In", Decimal("1000")) == "BUY"
    assert _normalize_tx_type("Dividend Reinvestment", Decimal("200")) == "BUY"
    assert _normalize_tx_type("Additional Purchase", Decimal("3000")) == "BUY"
    assert _normalize_tx_type("Switch-Out", Decimal("-1000")) == "SELL"
    assert _normalize_tx_type("SWP", Decimal("-500")) == "SELL"
    # Reversed purchase with negative amount must NOT become a SELL
    assert _normalize_tx_type("Purchase Reversal", Decimal("-5000")) == "CANCELLED"
    assert _normalize_tx_type("Systematic Investment Rejected", Decimal("-1000")) == "CANCELLED"


def test_epf_housing_count_and_gazette_citation():
    rule = get_operative_rule(date(2026, 12, 1), "PARTIAL_ESSENTIAL")
    assert rule is not None
    assert "G.S.R. 525(E)" in rule.notification_number
    assert rule.parameters["housing_max_count"] == 5

    entries = [
        {
            "member_id": "M1",
            "company_name": "Test Co",
            "transaction_date": "2023-01-01",
            "tx_type": "CONTRIBUTION",
            "particulars": "Cont",
            "ee_deposit": 100000,
            "er_deposit": 100000,
            "eps_contribution": 0,
            "ee_withdrawal": 0,
            "er_withdrawal": 0,
        },
        {
            "member_id": "M1",
            "company_name": "Test Co",
            "transaction_date": "2026-11-01",
            "tx_type": "CONTRIBUTION",
            "particulars": "Cont",
            "ee_deposit": 10000,
            "er_deposit": 10000,
            "eps_contribution": 0,
            "ee_withdrawal": 0,
            "er_withdrawal": 0,
        },
    ]
    res = evaluate_epf_eligibility(
        entries,
        as_of_date=date(2026, 12, 1),
        member_declarations={"previous_housing_withdrawals": 1},
    )
    housing = next(
        c for c in res["cards"]["partial_withdrawal"]["calculation_breakdown"]["sub_categories"]
        if "Housing" in c["category"]
    )
    assert housing["eligible"] is True
    assert housing["remaining_count"] == 4


def test_wealth_history_labels_cost_vs_market_and_growth():
    out = build_monthly_net_worth_series(
        actual_snapshots=[{"snapshot_date": "2026-12-31", "net_worth": 150000, "gross_assets": 150000, "total_liabilities": 0}],
        in_txs=[{"execution_date": "2026-11-10", "transaction_type": "BUY", "gross_amount": 100000}],
        us_lots=[],
        epf_entries=[],
        bs_items=[],
        current_totals={"gross_assets_inr": 150000, "net_worth_inr": 150000, "total_liabilities_inr": 0, "india_investments_inr": 150000},
        usd_inr_rate=85.0,
        months=3,
        as_of=date(2026, 12, 31),
        end_date="2026-12-31",
    )
    pts = {p["month"]: p for p in out["series"]}
    assert pts["2026-11"]["valuation_basis"] == "COST_BASIS_RECONSTRUCTED"
    assert pts["2026-11"]["contributions_inr"] == 100000.0
    assert pts["2026-11"]["market_growth_inr"] is None

    assert pts["2026-12"]["valuation_basis"] == "MARKET_SNAPSHOT"
    assert pts["2026-12"]["contributions_inr"] == 100000.0
    assert pts["2026-12"]["market_growth_inr"] == 50000.0


def test_salary_narration_matching_rejects_generic_transfers():
    assert _narration_matches_employer("NEFT CR-12345-FRIEND REFUND", "Acme Corp India Pvt Ltd") is False
    assert _narration_matches_employer("IMPS-9988776655", "Acme Corp India Pvt Ltd") is False
    assert _narration_matches_employer("NEFT CR INDIA TECHNOLOGIES", "Acme Corp India Pvt Ltd") is False
    assert _narration_matches_employer("NEFT CR ACME PAYROLL", "Acme Corp India Pvt Ltd") is True
    assert _narration_matches_employer("SAL CR DEC 2026", "Acme Corp India Pvt Ltd") is True
