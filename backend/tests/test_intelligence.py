"""Phase 5 unit tests: MF/Equity Overlap & Portfolio Rebalancing Engine."""

from datetime import date, timedelta
from decimal import Decimal
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app import intelligence  # noqa: E402
from app.fx_rates import FxRateResolver  # noqa: E402
from app.intelligence import (  # noqa: E402
    compute_overlap_from_records,
    compute_rebalance_plan,
    compute_tax_harvesting_simulation,
)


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


class _FakeResult:
    def __init__(self, rows):
        self._rows = rows

    def fetchall(self):
        return self._rows

    def fetchone(self):
        return self._rows[0] if self._rows else None


class _FakeConn:
    def __init__(self, in_rows, us_rows):
        self._in_rows = in_rows
        self._us_rows = us_rows

    def execute(self, sql, _params=()):
        if "FROM consolidated_holdings" in sql:
            return _FakeResult(self._in_rows)
        if "FROM us_stock_lots" in sql:
            return _FakeResult(self._us_rows)
        raise AssertionError(f"Unexpected SQL: {sql}")


def test_tax_harvesting_simulation_india_keys_and_no_us_112a_exemption(monkeypatch):
    today = date.today()
    old_acq = today - timedelta(days=900)  # > 2 years (long term for US shares)
    new_acq = today - timedelta(days=100)  # < 2 years (short term for US shares)

    fx = FxRateResolver(
        [
            {"rate_date": old_acq.isoformat(), "tt_buy": 80.0, "tt_sell": 81.0},
            {"rate_date": new_acq.isoformat(), "tt_buy": 80.0, "tt_sell": 81.0},
            {"rate_date": today.isoformat(), "tt_buy": 80.0, "tt_sell": 81.0},
        ]
    )
    monkeypatch.setattr(intelligence, "get_fx_resolver", lambda _ccy="USD": fx)

    # Match exact shape returned by app.compare.get_holding_horizon_analysis
    monkeypatch.setattr(
        intelligence,
        "get_holding_horizon_analysis",
        lambda user_id=1: {
            "cutoff_date": (today - timedelta(days=365)).isoformat(),
            "summary": {
                "All": {
                    "lt_invested": 300000.0,
                    "lt_current": 525000.0,
                    "lt_pnl": 225000.0,
                    "lt_pct": 70.0,
                    "st_invested": 100000.0,
                    "st_current": 150000.0,
                    "st_pnl": 50000.0,
                    "st_pct": 30.0,
                    "unclassified_current": 0.0,
                }
            },
            "items": [],
        },
    )

    conn = _FakeConn(
        in_rows=[
            {
                "source_system": "Zerodha",
                "asset_class": "Equity",
                "instrument_name": "SAMPLE CO",
                "symbol": "SAMPLE",
                "invested_value": 100000.0,
                "current_value": 90000.0,
                "unrealized_pnl": -10000.0,
            }
        ],
        us_rows=[
            # US LT gain = (2250 - 1000) * 80 = 100,000 INR -> taxed at 12.5% WITHOUT 1.25L exemption = 12,500 INR
            {
                "symbol": "ACME",
                "broker_platform": "Fidelity",
                "share_source": "RS",
                "acquired_date": old_acq,
                "quantity": 10,
                "cost_basis": 1000.0,
                "market_value": 2250.0,
                "gain_loss": 1250.0,
            },
            # US ST gain = (1250 - 1000) * 80 = 20,000 INR -> taxed at 30% = 6,000 INR
            {
                "symbol": "ACME",
                "broker_platform": "Fidelity",
                "share_source": "RS",
                "acquired_date": new_acq,
                "quantity": 5,
                "cost_basis": 1000.0,
                "market_value": 1250.0,
                "gain_loss": 250.0,
            },
        ],
    )

    res = compute_tax_harvesting_simulation(conn, user_id=1)
    summary = res["summary"]
    assert summary["us_lt_unrealized_gain_inr"] == 100000.0
    assert summary["us_st_unrealized_gain_inr"] == 20000.0
    assert summary["estimated_tax_on_us_gains_inr"] == 18500.0
    assert summary["india_lt_unrealized_gain_inr"] == 225000.0
    assert summary["india_st_unrealized_gain_inr"] == 50000.0
    assert summary["combined_lt_unrealized_gain_inr"] == 325000.0
    # India LT tax: (225,000 - 125,000) * 0.125 = 12,500; India ST tax: 50,000 * 0.20 = 10,000
    assert summary["estimated_tax_on_india_gains_inr"] == 22500.0
    assert summary["harvestable_loss_inr"] == 10000.0


def test_tax_harvesting_simulation_below_112a_limit_and_losses(monkeypatch):
    today = date.today()
    old_acq = today - timedelta(days=900)
    new_acq = today - timedelta(days=120)

    fx = FxRateResolver([{"rate_date": old_acq.isoformat(), "tt_buy": 80.0, "tt_sell": 81.0}])
    monkeypatch.setattr(intelligence, "get_fx_resolver", lambda _ccy="USD": fx)
    monkeypatch.setattr(
        intelligence,
        "get_holding_horizon_analysis",
        lambda user_id=1: {
            "cutoff_date": (today - timedelta(days=365)).isoformat(),
            "summary": {"All": {"lt_pnl": 80000.0, "st_pnl": -15000.0}},
            "items": [],
        },
    )

    conn = _FakeConn(
        in_rows=[
            {
                "source_system": "Groww",
                "asset_class": "Equity",
                "instrument_name": "SYNTH LT CO",
                "symbol": "SLT",
                "invested_value": Decimal("100000.00"),
                "current_value": Decimal("180000.00"),
                "unrealized_pnl": Decimal("80000.00"),
            },
            {
                "source_system": "Zerodha",
                "asset_class": "Equity",
                "instrument_name": "SYNTH ST CO",
                "symbol": "SST",
                "invested_value": Decimal("100000.00"),
                "current_value": Decimal("85000.00"),
                "unrealized_pnl": Decimal("-15000.00"),
            },
        ],
        us_rows=[
            # US LT gain = (2000 - 1000) * 80 = 80,000 INR -> still taxed at 12.5% = 10,000 (no 1.25L exemption!)
            {
                "symbol": "ACME",
                "broker_platform": "Fidelity",
                "share_source": "RS",
                "acquired_date": old_acq.isoformat(),  # ISO string input
                "quantity": Decimal("10"),
                "cost_basis": Decimal("1000.00"),
                "market_value": Decimal("2000.00"),
                "gain_loss": Decimal("1000.00"),
            },
            # US ST loss = (800 - 1000) * 80 = -16,000 INR -> harvest candidate, 0 tax
            {
                "symbol": "BETA",
                "broker_platform": "Schwab",
                "share_source": "ESPP",
                "acquired_date": new_acq.isoformat(),
                "quantity": Decimal("5"),
                "cost_basis": Decimal("1000.00"),
                "market_value": Decimal("800.00"),
                "gain_loss": Decimal("-200.00"),
            },
        ],
    )

    summary = compute_tax_harvesting_simulation(conn, user_id=1)["summary"]
    assert summary["india_lt_unrealized_gain_inr"] == 80000.0
    assert summary["estimated_tax_on_india_gains_inr"] == 0.0
    assert summary["us_lt_unrealized_gain_inr"] == 80000.0
    assert summary["us_st_unrealized_gain_inr"] == 0.0
    assert summary["us_unrealized_loss_inr"] == -16000.0
    assert summary["estimated_tax_on_us_gains_inr"] == 10000.0
    assert summary["harvestable_loss_inr"] == 31000.0
    parts = (
        summary["india_lt_unrealized_gain_inr"]
        + summary["india_st_unrealized_gain_inr"]
        + summary["india_unclassified_unrealized_pnl_inr"]
        + summary["us_lt_unrealized_gain_inr"]
        + summary["us_st_unrealized_gain_inr"]
        + summary["us_unrealized_loss_inr"]
    )
    assert round(parts, 2) == summary["total_unrealized_pnl_inr"]


def test_tax_harvesting_simulation_survives_horizon_error(monkeypatch, caplog):
    today = date.today()
    old_acq = today - timedelta(days=900)
    fx = FxRateResolver([{"rate_date": old_acq.isoformat(), "tt_buy": 80.0, "tt_sell": 81.0}])
    monkeypatch.setattr(intelligence, "get_fx_resolver", lambda _ccy="USD": fx)
    monkeypatch.setattr(
        intelligence,
        "get_holding_horizon_analysis",
        lambda user_id=1: (_ for _ in ()).throw(RuntimeError("horizon failure")),
    )

    conn = _FakeConn(
        in_rows=[],
        us_rows=[
            {
                "symbol": "ACME",
                "broker_platform": "Fidelity",
                "share_source": "RS",
                "acquired_date": old_acq,
                "quantity": 1,
                "cost_basis": 1000.0,
                "market_value": 2000.0,
                "gain_loss": 1000.0,
            }
        ],
    )
    with caplog.at_level("WARNING"):
        res = compute_tax_harvesting_simulation(conn, user_id=1)

    assert res["summary"]["india_lt_unrealized_gain_inr"] == 0.0
    assert res["summary"]["india_st_unrealized_gain_inr"] == 0.0
    assert res["summary"]["estimated_tax_on_india_gains_inr"] == 0.0
    assert res["summary"]["estimated_tax_on_us_gains_inr"] == 10000.0
    assert any("horizon failure" in rec.message for rec in caplog.records)
