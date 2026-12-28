"""Phase 3 tests: transaction-level idempotency, overlapping ledger deduplication, and US lot snapshot safety."""

from datetime import date
from decimal import Decimal
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import pytest

from app import ingest  # noqa: E402
from app.ingest import (  # noqa: F401, E402
    _count_superseded_us_lots,
    _load_existing_dedup_sets,
    _supersede_us_lot_snapshots,
    ingest_directory,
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


class _FakeTxConn:
    def __init__(self, source_files=None):
        self.source_files = list(source_files or [])
        self.events = []
        self.commits = 0
        self.rollbacks = 0
        self.closed = False

    def execute(self, sql: str, params=None):
        q = " ".join(sql.split()).upper()
        if q.startswith("DELETE FROM SOURCE_FILES"):
            self.events.append("DELETE")
            return _FakeCursor()
        if "FROM SOURCE_FILES WHERE USER_ID = ?" in q:
            return _FakeCursor(self.source_files)
        if "FROM BROKER_FUND_LEDGER WHERE USER_ID = ?" in q:
            return _FakeCursor([])
        if "FROM CONSOLIDATED_TRANSACTIONS WHERE USER_ID = ?" in q:
            return _FakeCursor([])
        if "FROM CONSOLIDATED_HOLDINGS WHERE USER_ID = ?" in q:
            return _FakeCursor([])
        raise AssertionError(f"Unexpected SQL: {sql}")

    def commit(self) -> None:
        self.commits += 1
        self.events.append("COMMIT")

    def rollback(self) -> None:
        self.rollbacks += 1
        self.events.append("ROLLBACK")

    def close(self) -> None:
        self.closed = True


def test_force_sync_does_not_delete_when_parse_fails(tmp_path, monkeypatch):
    f1 = tmp_path / "good.csv"
    f2 = tmp_path / "bad.csv"
    f1.write_text("a,b\n1,2\n")
    f2.write_text("broken\n")

    conn = _FakeTxConn()
    monkeypatch.setattr(ingest, "init_db", lambda _db_path=None: None)
    monkeypatch.setattr(ingest, "get_connection", lambda _db_path=None: conn)

    def _fake_parse(path: Path):
        if path.name == "bad.csv":
            raise ValueError("corrupt statement")
        return ParsedStatement(statement_type="groww_fund_ledger")

    monkeypatch.setattr(ingest, "_parse_any_file", _fake_parse)

    res = ingest_directory(force_reparse=True, explicit_files=[f1, f2], user_id=1)
    assert res == [{"filename": "bad.csv", "status": "error", "error": "corrupt statement"}]
    assert "DELETE" not in conn.events
    assert conn.commits == 0
    assert conn.closed is True


def test_non_force_sync_skips_bad_file_and_imports_valid_files(tmp_path, monkeypatch):
    f1 = tmp_path / "good.csv"
    f2 = tmp_path / "bad.pdf"
    f1.write_text("good")
    f2.write_text("bad")

    conn = _FakeTxConn()
    monkeypatch.setattr(ingest, "init_db", lambda _db_path=None: None)
    monkeypatch.setattr(ingest, "get_connection", lambda _db_path=None: conn)

    def _fake_parse(path: Path):
        if path.name == "bad.pdf":
            raise ValueError("encrypted or corrupt pdf")
        return ParsedStatement(statement_type="groww_fund_ledger")

    def _fake_persist(c, _uid, fp, _fh, _parsed, _ls, _ok, commit=True):
        assert commit is False
        c.events.append(f"PERSIST:{fp.name}")
        return {"filename": fp.name, "status": "imported"}

    monkeypatch.setattr(ingest, "_parse_any_file", _fake_parse)
    monkeypatch.setattr(ingest, "persist_parsed_statement", _fake_persist)
    monkeypatch.setattr(ingest, "reconcile_paytm_demat_cost_basis", lambda *_a, **_kw: None)

    res = ingest_directory(force_reparse=False, explicit_files=[f1, f2], user_id=1)
    by_name = {r["filename"]: r for r in res}
    assert by_name["good.csv"]["status"] == "imported"
    assert by_name["bad.pdf"]["status"] == "error"
    assert "encrypted" in by_name["bad.pdf"]["error"]
    assert conn.events == ["PERSIST:good.csv", "COMMIT"]
    assert conn.commits == 1


def test_force_sync_replaces_and_commits_in_single_transaction(tmp_path, monkeypatch):
    f1 = tmp_path / "first.csv"
    f2 = tmp_path / "second.csv"
    f1.write_text("file1")
    f2.write_text("file2")

    conn = _FakeTxConn()
    monkeypatch.setattr(ingest, "init_db", lambda _db_path=None: None)
    monkeypatch.setattr(ingest, "get_connection", lambda _db_path=None: conn)
    monkeypatch.setattr(
        ingest,
        "_parse_any_file",
        lambda _p: ParsedStatement(statement_type="groww_fund_ledger"),
    )

    def _fake_persist(c, _uid, fp, _fh, _parsed, _ls, _ok, commit=True):
        assert commit is False
        c.events.append(f"PERSIST:{fp.name}")
        return {"filename": fp.name, "status": "imported"}

    def _fake_reconcile(c, user_id=1, commit=True):
        assert commit is False
        c.events.append("RECONCILE")

    monkeypatch.setattr(ingest, "persist_parsed_statement", _fake_persist)
    monkeypatch.setattr(ingest, "reconcile_paytm_demat_cost_basis", _fake_reconcile)

    res = ingest_directory(force_reparse=True, explicit_files=[f1, f2], user_id=1)
    assert [r["filename"] for r in res] == ["first.csv", "second.csv"]
    assert conn.events == ["DELETE", "PERSIST:first.csv", "PERSIST:second.csv", "RECONCILE", "COMMIT"]
    assert conn.commits == 1
    assert conn.rollbacks == 0
    assert conn.closed is True


def test_force_sync_rolls_back_on_db_error_mid_batch(tmp_path, monkeypatch):
    f1 = tmp_path / "first.csv"
    f2 = tmp_path / "second.csv"
    f1.write_text("file1")
    f2.write_text("file2")

    conn = _FakeTxConn()
    monkeypatch.setattr(ingest, "init_db", lambda _db_path=None: None)
    monkeypatch.setattr(ingest, "get_connection", lambda _db_path=None: conn)
    monkeypatch.setattr(
        ingest,
        "_parse_any_file",
        lambda _p: ParsedStatement(statement_type="groww_fund_ledger"),
    )

    def _fake_persist(c, _uid, fp, _fh, _parsed, _ls, _ok, commit=True):
        assert commit is False
        if fp.name == "second.csv":
            raise RuntimeError("db constraint failure")
        c.events.append(f"PERSIST:{fp.name}")
        return {"filename": fp.name, "status": "imported"}

    monkeypatch.setattr(ingest, "persist_parsed_statement", _fake_persist)

    with pytest.raises(RuntimeError, match="db constraint failure"):
        ingest_directory(force_reparse=True, explicit_files=[f1, f2], user_id=1)

    assert conn.events == ["DELETE", "PERSIST:first.csv", "ROLLBACK"]
    assert conn.commits == 0
    assert conn.rollbacks == 1
    assert conn.closed is True


def test_scoped_force_sync_skips_existing_out_of_scope_files_without_parsing(tmp_path, monkeypatch):
    groww_file = tmp_path / "groww_ledger.csv"
    other_file = tmp_path / "other_statement.pdf"
    groww_file.write_text("groww")
    other_file.write_text("other")

    other_hash = ingest._sha256(other_file)
    groww_hash = ingest._sha256(groww_file)

    conn = _FakeTxConn(
        source_files=[
            {"file_hash": groww_hash, "rows_parsed": 5, "statement_type": "groww_fund_ledger"},
            {"file_hash": other_hash, "rows_parsed": 10, "statement_type": "cams_pdf_cas"},
        ]
    )
    monkeypatch.setattr(ingest, "init_db", lambda _db_path=None: None)
    monkeypatch.setattr(ingest, "get_connection", lambda _db_path=None: conn)

    parsed_files = []

    def _fake_parse(path: Path):
        parsed_files.append(path.name)
        if path.name == "other_statement.pdf":
            raise AssertionError("Out-of-scope file must not be parsed during scoped force sync")
        return ParsedStatement(statement_type="groww_fund_ledger")

    def _fake_persist(c, _uid, fp, _fh, _parsed, _ls, _ok, commit=True):
        assert commit is False
        c.events.append(f"PERSIST:{fp.name}")
        return {"filename": fp.name, "status": "imported"}

    monkeypatch.setattr(ingest, "_parse_any_file", _fake_parse)
    monkeypatch.setattr(ingest, "persist_parsed_statement", _fake_persist)
    monkeypatch.setattr(ingest, "reconcile_paytm_demat_cost_basis", lambda *_a, **_kw: None)

    res = ingest_directory(
        force_reparse=True,
        platform="Groww",
        asset_type="All",
        explicit_files=[groww_file, other_file],
        user_id=1,
    )
    assert parsed_files == ["groww_ledger.csv"]
    by_name = {r["filename"]: r["status"] for r in res}
    assert by_name["other_statement.pdf"] == "skipped_out_of_scope"
    assert by_name["groww_ledger.csv"] == "imported"
    assert conn.events == ["DELETE", "PERSIST:groww_ledger.csv", "COMMIT"]


def test_ledger_and_order_dedup_handles_mixed_types_and_whitespace():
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
        statement_type="groww_fund_ledger",
        transactions=[
            # Duplicate of DB row with whitespace + timestamp ISO date
            {
                "source_system": "Paytm_EQ",
                "asset_class": "Equity",
                "instrument_name": "SYNTH",
                "isin": " INE000000001 ",
                "symbol": "SYNTH",
                "transaction_type": "BUY",
                "quantity": "1",
                "unit_price": "100",
                "gross_amount": "100",
                "external_order_id": " ORD-100 ",
                "execution_date": "2026-01-10T00:00:00",
            },
            # Two partial fills sharing ORD-200 in the same file are intentionally preserved
            {
                "source_system": "Paytm_EQ",
                "asset_class": "Equity",
                "instrument_name": "SYNTH",
                "isin": "INE000000001",
                "symbol": "SYNTH",
                "transaction_type": "BUY",
                "quantity": "2",
                "unit_price": "100",
                "gross_amount": "200",
                "external_order_id": "ORD-200",
                "execution_date": "2026-01-11",
            },
            {
                "source_system": "Paytm_EQ",
                "asset_class": "Equity",
                "instrument_name": "SYNTH",
                "isin": "INE000000001",
                "symbol": "SYNTH",
                "transaction_type": "BUY",
                "quantity": "2",
                "unit_price": "100",
                "gross_amount": "200",
                "external_order_id": "ORD-200",
                "execution_date": "2026-01-11",
            },
        ],
        fund_ledger=[
            # Duplicate using float/int/None/whitespace against DB Decimal/date
            {
                "source_platform": " Groww ",
                "transaction_date": "2026-01-10T00:00:00",
                "transaction_type": " DEPOSIT ",
                "narration": "  UPI DEPOSIT  ",
                "debit": None,
                "credit": 5000.0,
                "balance": 5000,
            },
            {
                "source_platform": "Groww",
                "transaction_date": "2026-01-12",
                "transaction_type": "DEPOSIT",
                "narration": "UPI DEPOSIT 2",
                "debit": "",
                "credit": "2500.5",
                "balance": "7500.50",
            },
        ],
    )
    res = persist_parsed_statement(
        conn,
        user_id=1,
        file_path=Path("mixed.xlsx"),
        file_hash="hash_mixed",
        parsed=parsed,
        existing_ledger_sigs=existing_ledger,
        existing_order_keys=existing_orders,
    )
    # ORD-100 skipped (cross-file match with whitespace/timestamp); both ORD-200 partial fills kept
    assert res["transactions_count"] == 2
    assert res["fund_ledger_count"] == 1
    assert conn.transactions[-1]["external_order_id"] == "ORD-200"
    assert conn.ledger[-1]["narration"] == "UPI DEPOSIT 2"


def test_force_sync_skips_duplicate_hash_within_same_batch(tmp_path, monkeypatch):
    dir_a = tmp_path / "a"
    dir_b = tmp_path / "b"
    dir_a.mkdir()
    dir_b.mkdir()
    f1 = dir_a / "copy1.csv"
    f2 = dir_b / "copy2.csv"
    f1.write_text("identical-content")
    f2.write_text("identical-content")

    conn = _FakeTxConn()
    monkeypatch.setattr(ingest, "init_db", lambda _db_path=None: None)
    monkeypatch.setattr(ingest, "get_connection", lambda _db_path=None: conn)
    monkeypatch.setattr(
        ingest,
        "_parse_any_file",
        lambda _p: ParsedStatement(statement_type="groww_fund_ledger"),
    )
    persisted = []
    monkeypatch.setattr(
        ingest,
        "persist_parsed_statement",
        lambda _c, _u, fp, _fh, _p, _ls, _ok, commit=True: (
            persisted.append(fp.name),
            {"filename": fp.name, "status": "imported"},
        )[1],
    )
    monkeypatch.setattr(ingest, "reconcile_paytm_demat_cost_basis", lambda *_a, **_kw: None)

    res = ingest_directory(force_reparse=True, explicit_files=[f1, f2], user_id=1)
    assert persisted == ["copy1.csv"]
    assert {r["filename"]: r["status"] for r in res} == {
        "copy1.csv": "imported",
        "copy2.csv": "skipped_duplicate",
    }


def test_scoped_force_sync_deletes_only_bank_and_non_force_skips_existing(tmp_path, monkeypatch):
    bank_file = tmp_path / "bank.csv"
    bank_file.write_text("bank-data")
    bank_hash = ingest._sha256(bank_file)

    deleted_params = []

    class _CapturingConn(_FakeTxConn):
        def execute(self, sql: str, params=None):
            q = " ".join(sql.split()).upper()
            if q.startswith("DELETE FROM SOURCE_FILES"):
                deleted_params.append(list(params))
                self.events.append("DELETE")
                return _FakeCursor()
            return super().execute(sql, params)

    # Non-force sync must skip existing in-scope file without parsing
    conn_nf = _CapturingConn(
        source_files=[{"file_hash": bank_hash, "rows_parsed": 42, "statement_type": "bank_statement"}]
    )
    monkeypatch.setattr(ingest, "init_db", lambda _db_path=None: None)
    monkeypatch.setattr(ingest, "get_connection", lambda _db_path=None: conn_nf)
    monkeypatch.setattr(
        ingest,
        "_parse_any_file",
        lambda _p: (_ for _ in ()).throw(AssertionError("Should not re-parse existing file on non-force sync")),
    )
    res_nf = ingest_directory(force_reparse=False, platform="Bank", explicit_files=[bank_file], user_id=1)
    assert res_nf == [{"filename": "bank.csv", "status": "skipped_duplicate", "rows_parsed": 42}]
    assert deleted_params == []

    # Force sync with platform="Bank" deletes ONLY bank_statement
    conn_f = _CapturingConn(
        source_files=[{"file_hash": bank_hash, "rows_parsed": 42, "statement_type": "bank_statement"}]
    )
    monkeypatch.setattr(ingest, "get_connection", lambda _db_path=None: conn_f)
    monkeypatch.setattr(ingest, "_parse_any_file", lambda _p: ParsedStatement(statement_type="bank_statement"))
    monkeypatch.setattr(
        ingest,
        "persist_parsed_statement",
        lambda _c, _u, fp, _fh, _p, _ls, _ok, commit=True: {"filename": fp.name, "status": "imported"},
    )
    monkeypatch.setattr(ingest, "reconcile_paytm_demat_cost_basis", lambda *_a, **_kw: None)

    res_f = ingest_directory(force_reparse=True, platform="Bank", explicit_files=[bank_file], user_id=1)
    assert res_f == [{"filename": "bank.csv", "status": "imported"}]
    assert deleted_params == [[1, "bank_statement"]]
