"""Phase 7.6 tests: data completeness summary and /api/data-quality/completeness endpoint."""

from pathlib import Path
import sys
from unittest.mock import patch

from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.data_quality import get_data_completeness_summary  # noqa: E402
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
