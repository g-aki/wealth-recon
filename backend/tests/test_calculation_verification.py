"""Phase 4 independent reference-case tests for FIFO capital gains, XIRR, FX rates, and corporate actions."""

from datetime import date
from decimal import Decimal
from pathlib import Path
import sys
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.analytics import compute_xirr, get_indian_capital_gains  # noqa: E402
from app.corporate_actions import apply_actions_to_transactions  # noqa: E402
from app.fx_rates import FxRateResolver  # noqa: E402


class _FakeCursor:
    def __init__(self, rows):
        self._rows = rows

    def fetchall(self):
        return list(self._rows)


class _FakeAnalyticsConn:
    def __init__(self, rows):
        self._rows = rows

    def execute(self, _sql, _params=None):
        return _FakeCursor(self._rows)

    def close(self):
        return None


def test_fifo_indian_capital_gains_hand_calculated_multi_lot_and_unmatched_sell():
    # Hand-calculated reference:
    # Buy 10 @ 100 on 2024-01-10 (cost = 1000)
    # Buy 10 @ 120 on 2025-02-01 (cost = 1200)
    # Sell 15 @ 150 on 2025-06-15 (FY 2025-26, proceeds = 2250)
    #   -> Lot 1: 10 units, 522 days (>365 -> LTCG), buy 1000, sell 1500, gain = 500
    #   -> Lot 2:  5 units, 134 days (<=365 -> STCG), buy 600, sell 750, gain = 150
    # Unmatched sell: Sell 5 @ 200 on 2025-07-01 of OTHER -> reported in unmatched_sells
    rows = [
        {
            "id": 1,
            "source_system": "Zerodha",
            "asset_class": "Equity",
            "instrument_name": "SYNTH_A",
            "isin": "INE000000001",
            "transaction_type": "BUY",
            "quantity": "10",
            "unit_price": "100",
            "gross_amount": "1000",
            "execution_date": "2024-01-10",
        },
        {
            "id": 2,
            "source_system": "Zerodha",
            "asset_class": "Equity",
            "instrument_name": "SYNTH_A",
            "isin": "INE000000001",
            "transaction_type": "BUY",
            "quantity": "10",
            "unit_price": "120",
            "gross_amount": "1200",
            "execution_date": "2025-02-01",
        },
        {
            "id": 3,
            "source_system": "Zerodha",
            "asset_class": "Equity",
            "instrument_name": "SYNTH_A",
            "isin": "INE000000001",
            "transaction_type": "SELL",
            "quantity": "15",
            "unit_price": "150",
            "gross_amount": "2250",
            "execution_date": "2025-06-15",
        },
        {
            "id": 4,
            "source_system": "Zerodha",
            "asset_class": "Equity",
            "instrument_name": "SYNTH_B",
            "isin": "INE000000002",
            "transaction_type": "SELL",
            "quantity": "5",
            "unit_price": "200",
            "gross_amount": "1000",
            "execution_date": "2025-07-01",
        },
    ]

    with patch("app.analytics.get_connection", return_value=_FakeAnalyticsConn(rows)):
        res = get_indian_capital_gains(user_id=1)

    assert len(res["by_fy"]) == 1
    fy_row = res["by_fy"][0]
    assert fy_row["financial_year"] == "FY 2025-26"
    assert fy_row["ltcg_gain"] == 500.0
    assert fy_row["stcg_gain"] == 150.0
    assert fy_row["total_gain"] == 650.0

    assert len(res["unmatched_sells"]) == 1
    assert res["unmatched_sells"][0]["instrument_name"] == "SYNTH_B"
    assert res["unmatched_sells"][0]["unmatched_qty"] == 5.0


def test_xirr_multi_cashflow_exact_ten_percent_reference():
    # 1000 * 1.1^2 + 1000 * 1.1 = 1210 + 1100 = 2310 => exact 10% p.a.
    cashflows = [
        (date(2024, 1, 1), -1000.0),
        (date(2025, 1, 1), -1000.0),
        (date(2026, 1, 1), 2310.0),
    ]
    xirr = compute_xirr(cashflows)
    assert xirr is not None
    assert 9.9 <= xirr <= 10.1


def test_fx_resolver_exact_prior_future_and_fallback_statuses():
    resolver = FxRateResolver(
        [
            {"rate_date": "2026-01-10", "tt_buy": "84.50", "tt_sell": "85.50"},
            {"rate_date": "2026-01-20", "tt_buy": "85.00", "tt_sell": "86.00"},
        ]
    )
    assert resolver.resolve(date(2026, 1, 10), "tt_buy") == (Decimal("84.50"), "2026-01-10", "EXACT")
    assert resolver.resolve(date(2026, 1, 15), "tt_sell") == (Decimal("85.50"), "2026-01-10", "NEAREST_PRIOR")
    assert resolver.resolve(date(2026, 1, 5), "tt_buy") == (Decimal("84.50"), "2026-01-10", "NEAREST_FUTURE")

    empty_resolver = FxRateResolver([])
    assert empty_resolver.resolve(date(2026, 1, 5), "tt_buy") == (Decimal("85.00"), None, "DEFAULT_FALLBACK")


def test_corporate_actions_split_and_partial_sell_cost_basis():
    # Buy 10 @ 100 (cost=1000) -> 2:1 Split (qty=20, cost=1000) -> Sell 5 (25% of 20 -> remaining cost=750, qty=15)
    txs = [
        {
            "isin": "INE000000001",
            "symbol": "SYNTH",
            "instrument_name": "SYNTH",
            "execution_date": "2025-01-01",
            "transaction_type": "BUY",
            "quantity": "10",
            "gross_amount": "1000",
        },
        {
            "isin": "INE000000001",
            "symbol": "SYNTH",
            "instrument_name": "SYNTH",
            "execution_date": "2025-06-01",
            "transaction_type": "SELL",
            "quantity": "5",
            "gross_amount": "300",
        },
    ]
    actions = [
        {
            "id": 1,
            "isin": "INE000000001",
            "action_type": "SPLIT",
            "ex_date": "2025-03-01",
            "ratio_numerator": 2,
            "ratio_denominator": 1,
            "status": "APPROVED",
        },
        {
            "id": 2,
            "isin": "INE000000001",
            "action_type": "BONUS",
            "ex_date": "2025-04-01",
            "ratio_numerator": 1,
            "ratio_denominator": 1,
            "status": "PENDING",
        },
    ]

    res = apply_actions_to_transactions(txs, actions)
    pos = res["adjusted_positions"][0]
    assert pos["raw_net_qty"] == 5.0
    assert pos["adjusted_net_qty"] == 15.0
    assert pos["adjusted_cost_basis"] == 750.0
    assert len(pos["applied_actions"]) == 1


def test_fx_seed_path_outside_data_and_fails_loudly_when_missing(tmp_path, monkeypatch):
    import pytest
    from app import fx_rates

    assert "data" not in fx_rates.SBI_CSV_PATH.parts
    assert fx_rates.SBI_CSV_PATH.name == "sbi_tt_usd_inr.csv"
    assert fx_rates.SBI_CSV_PATH.exists()

    class _Cur:
        def fetchone(self):
            return {"cnt": 0}

    class _Conn:
        def execute(self, _sql, _params=None):
            return _Cur()

        def close(self):
            return None

    monkeypatch.setattr(fx_rates, "get_connection", lambda: _Conn())
    monkeypatch.setattr(fx_rates, "SBI_CSV_PATH", tmp_path / "missing.csv")
    with pytest.raises(FileNotFoundError, match="missing.csv"):
        fx_rates.ensure_fx_rates_seeded(force=True)
