import sys
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.db import PgConnection
from app.main import app


def test_all_domain_routers_mounted():
    paths = {r.path for r in app.routes if hasattr(r, "methods")}
    expected = {
        "/api/health",
        "/api/users",
        "/api/users/{user_id}/upload/preview",
        "/api/users/{user_id}/upload/commit",
        "/api/dashboard/summary",
        "/api/holdings",
        "/api/transactions",
        "/api/compare/mf",
        "/api/audit/cdsl-cas",
        "/api/us/portfolio",
        "/api/fx/rates",
        "/api/epf/summary",
        "/api/epf/eligibility",
        "/api/balance-sheet/summary",
        "/api/wealth/history",
        "/api/intelligence/overlap",
        "/api/planning/goals",
        "/api/forecasting/simulate",
        "/api/users/{user_id}/salary/records",
        "/api/users/{user_id}/salary/rsu-reconciliation",
    }
    missing = expected - paths
    assert not missing, f"Missing expected routes: {missing}"


def test_health_endpoint():
    client = TestClient(app)
    res = client.get("/api/health")
    assert res.status_code == 200
    assert res.json() == {"status": "ok"}


def test_epf_eligibility_masks_member_ids_in_api_response():
    synthetic_summary = {
        "has_epf": True,
        "entries": [
            {
                "member_id": "APHYD00000000000000001",
                "company_name": "Sample Corp A",
                "transaction_date": "2023-04-01",
                "tx_type": "CONTRIBUTION",
                "particulars": "Cont",
                "ee_deposit": 15000.0,
                "er_deposit": 15000.0,
                "eps_contribution": 1250.0,
                "ee_withdrawal": 0.0,
                "er_withdrawal": 0.0,
            },
            {
                "member_id": "APHYD00000000000000002",
                "company_name": "Sample Corp B",
                "transaction_date": "2024-05-01",
                "tx_type": "TRANSFER_IN",
                "particulars": "TRANSFER IN (Old Member Id- :APHYD00000000000000001 )",
                "ee_deposit": 15000.0,
                "er_deposit": 15000.0,
                "eps_contribution": 0.0,
                "ee_withdrawal": 0.0,
                "er_withdrawal": 0.0,
            },
        ],
    }

    client = TestClient(app)
    with patch("app.routers.us_epf.get_epf_summary", return_value=synthetic_summary):
        res = client.get("/api/epf/eligibility?user_id=1&calculation_date=2026-12-01")
    assert res.status_code == 200
    data = res.json()
    timeline = data["service_summary"]["timeline"]
    assert len(timeline) == 2
    assert timeline[0]["member_id"] == "XXXXXXXXXXXXXXXXXX0001"
    assert timeline[0]["transferred_to_member_id"] == "XXXXXXXXXXXXXXXXXX0002"
    assert timeline[1]["member_id"] == "XXXXXXXXXXXXXXXXXX0002"


class _FakeRawCursor:
    def __init__(self):
        self.executed = []
        self.description = [("id",)]
        self.rowcount = 1

    def execute(self, sql, params=None):
        self.executed.append((sql, params))

    def fetchone(self):
        return {"id": 42}

    def fetchall(self):
        return []


class _FakeRawConn:
    def __init__(self):
        self.closed = False
        self.cur = _FakeRawCursor()
        self.committed = False
        self.rolled_back = False

    def cursor(self, cursor_factory=None):
        return self.cur

    def commit(self):
        self.committed = True

    def rollback(self):
        self.rolled_back = True

    def close(self):
        self.closed = True


def test_pg_connection_sql_translation_and_context_manager():
    raw = _FakeRawConn()
    with PgConnection(raw) as conn:
        cur = conn.execute("INSERT INTO users (name) VALUES (?)", ("Test",))
        assert cur.lastrowid == 42
        assert raw.cur.executed[0][0].endswith("RETURNING id")
        assert "%s" in raw.cur.executed[0][0]

        # ON CONFLICT should not append RETURNING id
        conn.execute(
            "INSERT INTO fx_rates (rate_date) VALUES (?) ON CONFLICT (rate_date) DO NOTHING",
            ("2025-01-01",),
        )
        assert "RETURNING id" not in raw.cur.executed[1][0]

        # Empty executemany is a safe no-op
        conn.executemany("INSERT INTO fx_rates (rate_date) VALUES (?)", [])
    assert raw.closed is True
