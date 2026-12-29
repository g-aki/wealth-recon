"""Phase 0 baseline & regression tests: parser registry, XIRR, and snapshot superseding."""

from datetime import date
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import app.parsers  # noqa: F401, E402
from app.analytics import compute_xirr  # noqa: E402
from app.ingest import (  # noqa: E402
    _INDIAN_HOLDINGS_SNAPSHOT_TYPES,
    _supersede_indian_holdings_snapshots,
)
from app.parsers.base import _PARSERS  # noqa: E402


class _FakeCursor:
    def __init__(self, rows=None):
        self._rows = rows or []

    def fetchall(self):
        return list(self._rows)

    def fetchone(self):
        return self._rows[0] if self._rows else None


class _FakeConn:
    """Minimal in-memory fake connection for testing snapshot superseding SQL logic."""

    def __init__(self, source_files, holdings, transactions):
        self.source_files = list(source_files)
        self.holdings = list(holdings)
        self.transactions = list(transactions)

    def execute(self, sql: str, params=None):
        q = " ".join(sql.split()).upper()
        params = list(params or [])

        if q.startswith("SELECT ID FROM SOURCE_FILES WHERE USER_ID = ? AND STATEMENT_TYPE = ?"):
            uid, stype = params
            return _FakeCursor(
                [{"id": sf["id"]} for sf in self.source_files if sf["user_id"] == uid and sf["statement_type"] == stype]
            )

        if q.startswith("SELECT MAX(AS_OF_DATE) AS MAX_DT FROM CONSOLIDATED_HOLDINGS"):
            uid = params[0]
            sf_ids = set(params[1:])
            dts = [
                h["as_of_date"]
                for h in self.holdings
                if h["user_id"] == uid and h["source_file_id"] in sf_ids and h.get("as_of_date")
            ]
            return _FakeCursor([{"max_dt": max(dts) if dts else None}])

        if q.startswith("DELETE FROM CONSOLIDATED_HOLDINGS WHERE USER_ID = ? AND SOURCE_FILE_ID IN"):
            uid = params[0]
            sf_ids = set(params[1:])
            self.holdings = [
                h for h in self.holdings if not (h["user_id"] == uid and h["source_file_id"] in sf_ids)
            ]
            return _FakeCursor()

        if q.startswith("SELECT COUNT(*) AS CNT FROM CONSOLIDATED_HOLDINGS WHERE SOURCE_FILE_ID = ?"):
            sf_id = params[0]
            cnt = sum(1 for h in self.holdings if h["source_file_id"] == sf_id)
            return _FakeCursor([{"cnt": cnt}])

        if q.startswith("SELECT COUNT(*) AS CNT FROM CONSOLIDATED_TRANSACTIONS WHERE SOURCE_FILE_ID = ?"):
            sf_id = params[0]
            cnt = sum(1 for t in self.transactions if t["source_file_id"] == sf_id)
            return _FakeCursor([{"cnt": cnt}])

        if q.startswith("DELETE FROM SOURCE_FILES WHERE ID = ?"):
            sf_id = params[0]
            self.source_files = [sf for sf in self.source_files if sf["id"] != sf_id]
            return _FakeCursor()

        raise AssertionError(f"Unexpected SQL in fake connection: {sql}")


def test_parser_registry_loaded():
    assert len(_PARSERS) >= 11
    platforms = {p.platform_name for p in _PARSERS}
    assert {"Bank", "CAMS", "CDSL_CAS", "EPF", "Groww", "Paytm Money", "US Stocks", "Zerodha"}.issubset(platforms)


def test_compute_xirr_known_return_and_edge_cases():
    # 100 invested on 2025-01-01 -> 110 value on 2026-01-01 => ~10% XIRR
    xirr = compute_xirr([(date(2025, 1, 1), -100.0), (date(2026, 1, 1), 110.0)])
    assert xirr is not None
    assert 9.9 <= xirr <= 10.1

    # Edge cases: < 2 cashflows, same-sign cashflows, < 30 days window
    assert compute_xirr([(date(2025, 1, 1), -100.0)]) is None
    assert compute_xirr([(date(2025, 1, 1), -100.0), (date(2026, 1, 1), -50.0)]) is None
    assert compute_xirr([(date(2025, 1, 1), -100.0), (date(2025, 1, 15), 105.0)]) is None


def test_indian_holdings_snapshot_types_configured():
    assert _INDIAN_HOLDINGS_SNAPSHOT_TYPES == {
        "groww_mf_holdings",
        "groww_stocks_holdings",
        "paytm_mf_holdings",
        "paytm_stocks_holdings",
        "zerodha_stocks_holdings",
        "cams_pdf_cas",
        "cams_xls_holdings",
    }


def test_supersede_indian_holdings_snapshots_isolated_by_user_and_statement_type():
    conn = _FakeConn(
        source_files=[
            {"id": 10, "user_id": 1, "statement_type": "groww_stocks_holdings"},
            {"id": 11, "user_id": 1, "statement_type": "groww_mf_holdings"},
            {"id": 12, "user_id": 2, "statement_type": "groww_stocks_holdings"},
        ],
        holdings=[
            {"id": 1, "user_id": 1, "source_file_id": 10, "symbol": "INFY"},
            {"id": 2, "user_id": 1, "source_file_id": 10, "symbol": "TCS"},
            {"id": 3, "user_id": 1, "source_file_id": 11, "symbol": "NIFTYBEES"},
            {"id": 4, "user_id": 2, "source_file_id": 12, "symbol": "INFY"},
        ],
        transactions=[],
    )

    _supersede_indian_holdings_snapshots(
        conn,
        user_id=1,
        statement_type="groww_stocks_holdings",
        holdings=[{"symbol": "INFY"}],
    )

    # Prior groww_stocks_holdings for user 1 (sf_id=10) removed & orphaned source_file cleaned
    assert [h["id"] for h in conn.holdings] == [3, 4]
    assert [sf["id"] for sf in conn.source_files] == [11, 12]
