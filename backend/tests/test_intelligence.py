"""Phase 5 unit tests: MF/Equity Overlap & Portfolio Rebalancing Engine."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.intelligence import compute_overlap_from_records, compute_rebalance_plan  # noqa: E402


def test_compute_overlap_direct_and_mf_without_double_counting():
    holdings = [
        {"asset_class": "Equity", "instrument_name": "HDFC Bank", "isin": "INE040A01034", "current_value": 100000.0},
        {"asset_class": "MF", "instrument_name": "Nifty 50 Index Fund", "isin": "INF001", "current_value": 200000.0},
    ]
    disclosures = [
        {
            "fund_name": "Nifty 50 Index Fund",
            "disclosure_date": "2026-11-30",
            "stock_name": "HDFC Bank",
            "stock_isin": "INE040A01034",
            "sector": "Banking",
            "weight_pct": 10.0,
        },
        {
            "fund_name": "Nifty 50 Index Fund",
            "disclosure_date": "2026-11-30",
            "stock_name": "Reliance",
            "stock_isin": "INE002A01018",
            "sector": "Energy",
            "weight_pct": 8.0,
        },
    ]
    res = compute_overlap_from_records(holdings, disclosures)
    assert res["summary"]["overlapping_stocks_count"] == 1
    hdfc = next(x for x in res["underlying_exposures"] if x["stock_key"] == "INE040A01034")
    assert hdfc["direct_value_inr"] == 100000.0
    assert hdfc["indirect_mf_value_inr"] == 20000.0
    assert hdfc["total_exposure_inr"] == 120000.0
    assert hdfc["is_overlapping"] is True


def test_rebalance_fresh_investment_and_buy_sell():
    current = {"Indian Equity": 300000.0, "US Equity": 450000.0, "Debt & Retirement": 250000.0}
    targets = {"Indian Equity": 35.0, "US Equity": 30.0, "Debt & Retirement": 35.0}

    fresh = compute_rebalance_plan(current, targets, mode="FRESH_INVESTMENT")
    # Max current/target is US Equity: 450k / 0.30 = 1.5M => fresh capital = 500k
    assert fresh["fresh_capital_required_inr"] == 500000.0
    us_row = next(r for r in fresh["allocations"] if r["bucket"] == "US Equity")
    assert us_row["action"] == "HOLD"

    buy_sell = compute_rebalance_plan(current, targets, mode="BUY_SELL")
    us_bs = next(r for r in buy_sell["allocations"] if r["bucket"] == "US Equity")
    assert us_bs["action"] == "SELL"
    assert us_bs["action_amount_inr"] == -150000.0

    with pytest.raises(ValueError):
        compute_rebalance_plan(current, {"Indian Equity": 50.0, "US Equity": 40.0})
