"""Phase 3 tests: transaction-level idempotency, overlapping ledger deduplication, and US lot snapshot safety."""

from datetime import date
from decimal import Decimal
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.ingest import (  # noqa: F401, E402
    _count_superseded_us_lots,
    _load_existing_dedup_sets,
    _supersede_us_lot_snapshots,
    persist_parsed_statement,
)
from app.parsers.base import ParsedStatement  # noqa: E402


class _FakeCursor:
    def __init__(self, rows=None, lastrowid=None):
        self._rows = rows or []
        self.lastrowid = lastrowid

    def fetchall(self):
        return list(self._rows)

    def fetchone(self):
        return self._rows[0] if self._rows else None


class _FakeIngestConn:
    """In-memory fake connection for testing persist_parsed_statement and US lot superseding."""

    def __init__(self, source_files=None, us_lots=None, ledger_rows=None, tx_rows=None):
        self.source_files = list(source_files or [])
        self.us_lots = list(us_lots or [])
        self.holdings = []
        self.transactions = list(tx_rows or [])
        self.ledger = list(ledger_rows or [])
        self._next_sf_id = max((sf["id"] for sf in self.source_files), default=0) + 1

    def commit(self) -> None:
        return None

    def execute(self, sql: str, params=None):
        q = " ".join(sql.split()).upper()
        params = list(params or [])

        if q.startswith("SELECT ID FROM SOURCE_FILES WHERE USER_ID = ? AND STATEMENT_TYPE = ?"):
            uid, stype = params
            return _FakeCursor(
                [{"id": sf["id"]} for sf in self.source_files if sf["user_id"] == uid and sf["statement_type"] == stype]
            )

        if q.startswith("SELECT COUNT(*) AS CNT FROM US_STOCK_LOTS WHERE USER_ID = ? AND SOURCE_FILE_ID IN"):
            uid = params[0]
            share_src = params[-1]
            sym = params[-2]
            broker = params[-3]
            src_sys = params[-4]
            sf_ids = set(params[1:-4])
            cnt = sum(
                1
                for lot in self.us_lots
                if lot["user_id"] == uid
                and lot["source_file_id"] in sf_ids
                and lot["source_system"] == src_sys
                and lot["broker_platform"] == broker
                and lot["symbol"] == sym
                and (lot.get("share_source") or "") == share_src
            )
            return _FakeCursor([{"cnt": cnt}])

        if q.startswith("DELETE FROM US_STOCK_LOTS WHERE USER_ID = ? AND SOURCE_FILE_ID IN"):
            uid = params[0]
            share_src = params[-1]
            sym = params[-2]
            broker = params[-3]
            src_sys = params[-4]
            sf_ids = set(params[1:-4])
            self.us_lots = [
                lot
                for lot in self.us_lots
                if not (
                    lot["user_id"] == uid
                    and lot["source_file_id"] in sf_ids
                    and lot["source_system"] == src_sys
                    and lot["broker_platform"] == broker
                    and lot["symbol"] == sym
                    and (lot.get("share_source") or "") == share_src
                )
            ]
            return _FakeCursor()

        if q.startswith("DELETE FROM CONSOLIDATED_HOLDINGS WHERE USER_ID = ? AND SOURCE_FILE_ID IN"):
            return _FakeCursor()

        if q.startswith("DELETE FROM CONSOLIDATED_TRANSACTIONS WHERE USER_ID = ? AND SOURCE_FILE_ID IN"):
            return _FakeCursor()

        if q.startswith("SELECT COUNT(*) AS CNT FROM US_STOCK_LOTS WHERE SOURCE_FILE_ID = ?"):
            sf_id = params[0]
            cnt = sum(1 for lot in self.us_lots if lot["source_file_id"] == sf_id)
            return _FakeCursor([{"cnt": cnt}])

        if q.startswith("DELETE FROM SOURCE_FILES WHERE ID = ?"):
            sf_id = params[0]
            self.source_files = [sf for sf in self.source_files if sf["id"] != sf_id]
            return _FakeCursor()

        if q.startswith("INSERT INTO SOURCE_FILES"):
            sf_id = self._next_sf_id
            self._next_sf_id += 1
            self.source_files.append(
                {
                    "id": sf_id,
                    "user_id": params[0],
                    "filename": params[1],
                    "statement_type": params[3],
                    "file_hash": params[4],
                }
            )
            return _FakeCursor(lastrowid=sf_id)

        if q.startswith("INSERT INTO CONSOLIDATED_TRANSACTIONS"):
            self.transactions.append({"source_file_id": params[1], "external_order_id": params[13]})
            return _FakeCursor(lastrowid=len(self.transactions))

        if q.startswith("INSERT INTO BROKER_FUND_LEDGER"):
            self.ledger.append({"source_file_id": params[1], "narration": params[7]})
            return _FakeCursor(lastrowid=len(self.ledger))

        if "FROM BROKER_FUND_LEDGER WHERE USER_ID = ?" in q:
            return _FakeCursor(self.ledger)

        if "FROM CONSOLIDATED_TRANSACTIONS WHERE USER_ID = ? AND EXTERNAL_ORDER_ID IS NOT NULL" in q:
            return _FakeCursor([t for t in self.transactions if t.get("external_order_id") is not None])

        raise AssertionError(f"Unexpected SQL: {sql}")


def test_persist_deduplicates_overlapping_paytm_orders_and_ledger():
    # Seed existing DB rows using native Postgres types (date & Decimal)
    conn = _FakeIngestConn(
        ledger_rows=[
            {
                "source_platform": "Groww",
                "transaction_date": date(2026, 1, 10),
                "transaction_type": "DEPOSIT",
                "narration": "UPI DEPOSIT",
                "debit": Decimal("0.00"),
                "credit": Decimal("5000.00"),
                "balance": Decimal("5000.00"),
            }
        ],
        tx_rows=[
            {
                "source_system": "Paytm_EQ",
                "external_order_id": "ORD-100",
                "isin": "INE000000001",
                "execution_date": date(2026, 1, 10),
            }
        ],
    )
    existing_ledger, existing_orders = _load_existing_dedup_sets(conn, user_id=1)
    parsed = ParsedStatement(
        statement_type="paytm_eq_orders",
        transactions=[
            {
                "source_system": "Paytm_EQ",
                "asset_class": "Equity",
                "instrument_name": "SYNTH",
                "isin": "INE000000001",
                "symbol": "SYNTH",
                "transaction_type": "BUY",
                "quantity": "10",
                "unit_price": "100",
                "gross_amount": "1000",
                "external_order_id": "ORD-100",
                "execution_date": "2026-01-10",
            },
            {
                "source_system": "Paytm_EQ",
                "asset_class": "Equity",
                "instrument_name": "SYNTH",
                "isin": "INE000000001",
                "symbol": "SYNTH",
                "transaction_type": "BUY",
                "quantity": "5",
                "unit_price": "110",
                "gross_amount": "550",
                "external_order_id": "ORD-101",
                "execution_date": "2026-01-11",
            },
        ],
        fund_ledger=[
            {
                "source_platform": "Groww",
                "transaction_date": "2026-01-10",
                "transaction_type": "DEPOSIT",
                "narration": "UPI DEPOSIT",
                "debit": "0.00",
                "credit": "5000.00",
                "balance": "5000.00",
            },
            {
                "source_platform": "Groww",
                "transaction_date": "2026-01-12",
                "transaction_type": "DEPOSIT",
                "narration": "UPI DEPOSIT 2",
                "debit": "0.00",
                "credit": "2000.00",
                "balance": "7000.00",
            },
        ],
    )

    res = persist_parsed_statement(
        conn,
        user_id=1,
        file_path=Path("overlap_test.xlsx"),
        file_hash="hash_overlap_1",
        parsed=parsed,
        existing_ledger_sigs=existing_ledger,
        existing_order_keys=existing_orders,
    )
    assert res["status"] == "imported"
    assert res["transactions_count"] == 1
    assert res["fund_ledger_count"] == 1
    assert len(conn.transactions) == 2
    assert conn.transactions[-1]["external_order_id"] == "ORD-101"
    assert len(conn.ledger) == 2
    assert conn.ledger[-1]["narration"] == "UPI DEPOSIT 2"


def test_us_lot_snapshot_superseding_only_replaces_matching_symbol_and_share_source():
    conn = _FakeIngestConn(
        source_files=[{"id": 10, "user_id": 1, "statement_type": "us_rsu_lots"}],
        us_lots=[
            {"id": 1, "user_id": 1, "source_file_id": 10, "source_system": "US_RSU", "broker_platform": "E*TRADE", "symbol": "ACME", "share_source": "RSU"},
            {"id": 2, "user_id": 1, "source_file_id": 10, "source_system": "US_RSU", "broker_platform": "E*TRADE", "symbol": "ACME", "share_source": "ESPP"},
            {"id": 3, "user_id": 1, "source_file_id": 10, "source_system": "US_RSU", "broker_platform": "E*TRADE", "symbol": "OTHER", "share_source": "RSU"},
        ],
    )
    incoming = [
        {"source_system": "US_RSU", "broker_platform": "E*TRADE", "symbol": "ACME", "share_source": "RSU"},
    ]

    assert _count_superseded_us_lots(conn, user_id=1, statement_type="us_rsu_lots", us_lots=incoming) == 1
    _supersede_us_lot_snapshots(conn, user_id=1, statement_type="us_rsu_lots", us_lots=incoming)

    remaining_keys = {(l["symbol"], l["share_source"]) for l in conn.us_lots}
    assert remaining_keys == {("ACME", "ESPP"), ("OTHER", "RSU")}
    assert len(conn.source_files) == 1
