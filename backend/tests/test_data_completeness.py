"""Phase 7.6 tests: data completeness summary and /api/data-quality/completeness endpoint."""

from pathlib import Path
import sys
from unittest.mock import patch

from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app import data_quality  # noqa: E402
from app.data_quality import get_data_completeness_summary, run_data_quality_scan  # noqa: E402
from app.main import app  # noqa: E402


class _FakeCursor:
    def __init__(self, rows=None, single=None):
        self._rows = rows or []
        self._single = single

    def fetchall(self):
        return list(self._rows)

    def fetchone(self):
        return self._single


class _FakeCompletenessConn:
    def __init__(self, issues, pending_ca=0, us_lots=0, fx_rates=1):
        self.issues = issues
        self.pending_ca = pending_ca
        self.us_lots = us_lots
        self.fx_rates = fx_rates

    def execute(self, sql: str, _params=None):
        q = " ".join(sql.split()).upper()
        if "FROM DATA_QUALITY_ISSUES" in q:
            return _FakeCursor(rows=self.issues)
        if "FROM CORPORATE_ACTIONS" in q:
            assert "PENDING_APPROVAL" in q
            return _FakeCursor(single={"cnt": self.pending_ca})
        if "FROM US_STOCK_LOTS" in q:
            return _FakeCursor(single={"cnt": self.us_lots})
        if "FROM FX_RATES" in q:
            return _FakeCursor(single={"cnt": self.fx_rates})
        raise AssertionError(f"Unexpected SQL: {sql}")

    def close(self):
        return None


def test_data_completeness_summary_complete_vs_attention_needed():
    clean_conn = _FakeCompletenessConn(
        issues=[{"status": "RESOLVED", "category": "EPF", "severity": "MEDIUM"}],
        pending_ca=0,
        us_lots=2,
        fx_rates=10,
    )
    res_clean = get_data_completeness_summary(clean_conn, user_id=1)
    assert res_clean["completeness_status"] == "COMPLETE"
    assert res_clean["open_issues_count"] == 0
    assert res_clean["resolved_issues_count"] == 1
    assert res_clean["missing_fx_rates"] is False

    gap_conn = _FakeCompletenessConn(
        issues=[
            {"status": "OPEN", "category": "TIMELINE", "severity": "MEDIUM"},
            {"status": "OPEN", "category": "EPF", "severity": "MEDIUM"},
            {"status": "ACKNOWLEDGED", "category": "CASHFLOW", "severity": "LOW"},
        ],
        pending_ca=1,
        us_lots=3,
        fx_rates=0,
    )
    res_gap = get_data_completeness_summary(gap_conn, user_id=1)
    assert res_gap["completeness_status"] == "ATTENTION_NEEDED"
    assert res_gap["open_issues_count"] == 2
    assert res_gap["acknowledged_issues_count"] == 1
    assert res_gap["open_by_category"] == {"TIMELINE": 1, "EPF": 1}
    assert res_gap["pending_corporate_actions_count"] == 1
    assert res_gap["missing_fx_rates"] is True


def test_data_completeness_api_endpoint():
    fake_conn = _FakeCompletenessConn(issues=[], pending_ca=0, us_lots=0, fx_rates=1)
    with patch("app.routers.audit_analytics.get_connection", return_value=fake_conn):
        res = TestClient(app).get("/api/data-quality/completeness?user_id=1")
    assert res.status_code == 200
    assert res.json()["completeness_status"] == "COMPLETE"


class _FakeRawCursor:
    def __init__(self, store):
        self._store = store

    def execute(self, sql, params):
        self._store.upserts.append((sql, params))


class _FakeRawConn:
    def __init__(self, store):
        self._store = store

    def cursor(self):
        return _FakeRawCursor(self._store)


class _FakeScanConn:
    def __init__(self):
        self.upserts = []
        self.updates = []
        self._conn = _FakeRawConn(self)

    def execute(self, sql: str, params=None):
        q = " ".join(sql.split()).upper()
        if q.startswith("UPDATE DATA_QUALITY_ISSUES"):
            self.updates.append((sql, params))
            return _FakeCursor()
        if "FROM DATA_QUALITY_ISSUES" in q:
            return _FakeCursor(rows=[])
        return _FakeCursor()


def test_run_data_quality_scan_uses_real_keys_preserves_resolved_and_auto_closes(monkeypatch):
    conn = _FakeScanConn()
    monkeypatch.setattr(data_quality, "detect_data_quality_issues", lambda _conn, user_id=1: [])
    monkeypatch.setattr(
        data_quality,
        "get_statement_timeline_coverage",
        lambda user_id=1: {
            "paytm_eq_tradebook": {
                "missing_gaps": [
                    {
                        "statement_type": "Paytm Money Equity Tradebook",
                        "gap_start": "2024-01-01",
                        "gap_end": "2024-01-31",
                        "days_missing": 31,
                        "unmatched_settlements_count": 2,
                    }
                ]
            },
            "paytm_fund_ledger": {"missing_gaps": []},
            "bank_statements": [
                {
                    "bank_name": "SAMPLE_BANK",
                    "missing_gaps": [
                        {
                            "statement_type": "SAMPLE_BANK (FY 2024-25)",
                            "gap_start": "2024-04-01",
                            "gap_end": "2024-06-30",
                            "days_missing": 91,
                            "unmatched_settlements_count": 0,
                        }
                    ],
                }
            ],
        },
    )
    monkeypatch.setattr(
        data_quality,
        "get_cashflow_reconciliation",
        lambda user_id=1: {
            "transfer_items": [
                {
                    "bank_name": "SAMPLE_BANK",
                    "date": "2025-02-10",
                    "platform": "Groww",
                    "direction": "TO_BROKER",
                    "amount": 10000.0,
                    "status": "UNMATCHED",
                },
                {
                    "bank_name": "SAMPLE_BANK",
                    "date": "2025-02-11",
                    "platform": "Groww",
                    "direction": "TO_BROKER",
                    "amount": 5000.0,
                    "status": "MATCHED",
                },
            ]
        },
    )
    monkeypatch.setattr(
        data_quality,
        "get_epf_summary",
        lambda user_id=1: {
            "transfer_audit": {
                "missing_fys": [
                    {
                        "member_id": "XX****001",
                        "company_name": "SAMPLE CORP",
                        "expected_fy": "FY 2022-23",
                    }
                ]
            }
        },
    )

    res = run_data_quality_scan(conn, user_id=1)
    assert res["scanned_count"] == 4
    rule_ids = [params[2] for _sql, params in conn.upserts]
    assert rule_ids == [
        "DQ_TIMELINE_GAP",
        "DQ_TIMELINE_GAP",
        "DQ_UNMATCHED_BANK_CASHFLOW",
        "DQ_EPF_MISSING_FY",
    ]
    # Upsert preserves both ACKNOWLEDGED and RESOLVED statuses
    for sql, _params in conn.upserts:
        assert "IN ('ACKNOWLEDGED', 'RESOLVED')" in sql

    # Cleared issues auto-resolve using NOT IN detected_keys while preserving SALARY rows
    assert len(conn.updates) == 1
    upd_sql, upd_params = conn.updates[0]
    assert "SET status = 'RESOLVED'" in upd_sql
    assert "category NOT IN" in upd_sql
    assert "issue_key NOT IN" in upd_sql
    assert upd_params[0] == 1
    assert "SALARY" in upd_params
    assert len(upd_params) == 6


def test_run_data_quality_scan_skips_auto_close_for_failed_categories(monkeypatch):
    conn = _FakeScanConn()
    monkeypatch.setattr(data_quality, "detect_data_quality_issues", lambda _conn, user_id=1: [])
    monkeypatch.setattr(
        data_quality,
        "get_statement_timeline_coverage",
        lambda user_id=1: (_ for _ in ()).throw(RuntimeError("boom")),
    )
    monkeypatch.setattr(data_quality, "get_cashflow_reconciliation", lambda user_id=1: {"transfer_items": []})
    monkeypatch.setattr(data_quality, "get_epf_summary", lambda user_id=1: {"transfer_audit": {"missing_fys": []}})

    res = run_data_quality_scan(conn, user_id=1)
    assert res["scanned_count"] == 0
    assert len(conn.updates) == 1
    upd_sql, upd_params = conn.updates[0]
    assert "category NOT IN" in upd_sql
    assert upd_params == [1, "SALARY", "TIMELINE"]
