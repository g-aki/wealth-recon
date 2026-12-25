"""Phase 2 unit tests: Corporate action adjustments & deterministic data-quality detection."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.corporate_actions import apply_actions_to_transactions  # noqa: E402
from app.data_quality import detect_data_quality_issues  # noqa: E402


def test_apply_actions_split_and_bonus_preserves_raw_transactions():
    txs = [
        {
            "isin": "INE001A01036",
            "symbol": "TESTCO",
            "instrument_name": "Test Co",
            "transaction_type": "BUY",
            "quantity": 10,
            "gross_amount": 1000.0,
            "execution_date": "2024-01-10",
        },
        {
            "isin": "INE001A01036",
            "symbol": "TESTCO",
            "instrument_name": "Test Co",
            "transaction_type": "SELL",
            "quantity": 5,
            "gross_amount": 300.0,
            "execution_date": "2025-06-01",
        },
    ]
    actions = [
        {
            "id": 1,
            "isin": "INE001A01036",
            "symbol": "TESTCO",
            "instrument_name": "Test Co",
            "action_type": "SPLIT",
            "ex_date": "2024-06-01",
            "ratio_numerator": 2,
            "ratio_denominator": 1,
            "status": "APPROVED",
        },
        {
            "id": 2,
            "isin": "INE001A01036",
            "symbol": "TESTCO",
            "instrument_name": "Test Co",
            "action_type": "BONUS",
            "ex_date": "2025-01-01",
            "ratio_numerator": 1,
            "ratio_denominator": 1,
            "status": "APPROVED",
        },
    ]

    res = apply_actions_to_transactions(txs, actions)
    assert res["summary"]["approved_actions_count"] == 2
    pos = res["adjusted_positions"][0]
    # 10 bought -> 2:1 split => 20 -> 1:1 bonus => 40 -> 5 sold => 35
    assert pos["raw_net_qty"] == 5.0
    assert pos["adjusted_net_qty"] == 35.0
    # Raw transaction objects remain untouched
    assert txs[0]["quantity"] == 10


class _FakeDqCursor:
    def __init__(self, rows):
        self._rows = rows

    def fetchall(self):
        return self._rows


class _FakeDqConn:
    def execute(self, sql: str, params=None):
        if "FROM consolidated_holdings" in sql:
            return _FakeDqCursor(
                [{"id": 101, "source_system": "Groww", "instrument_name": "Bad Stock", "quantity": 0}]
            )
        if "FROM us_stock_lots" in sql:
            return _FakeDqCursor(
                [{"id": 202, "broker_platform": "Fidelity", "instrument_name": "Grant Lot", "symbol": "UNKNOWN_SYMBOL"}]
            )
        if "FROM consolidated_transactions" in sql:
            return _FakeDqCursor(
                [
                    {
                        "source_system": "Paytm_EQ",
                        "instrument_name": "INFY",
                        "execution_date": "2025-03-01",
                        "transaction_type": "BUY",
                        "quantity": 10,
                        "gross_amount": 15000,
                        "cnt": 2,
                    }
                ]
            )
        return _FakeDqCursor([])


def test_detect_data_quality_issues_deterministic():
    issues = detect_data_quality_issues(_FakeDqConn(), user_id=1)
    rule_ids = {i["rule_id"] for i in issues}
    assert rule_ids == {"DQ_INVALID_QTY_OR_PRICE", "DQ_UNMAPPED_SYMBOL", "DQ_DUPLICATE_TX"}
