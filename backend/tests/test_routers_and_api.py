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


def test_sync_defaults_to_non_destructive():
    client = TestClient(app)
    calls = []

    def _fake_ingest(force_reparse=False, platform="All", asset_type="All", user_id=1):
        calls.append({"force_reparse": force_reparse, "platform": platform, "asset_type": asset_type, "user_id": user_id})
        return []

    with patch("app.routers.users_ingest.ingest_directory", side_effect=_fake_ingest):
        res_default = client.post("/api/ingest/sync?user_id=1")
        res_force = client.post("/api/ingest/sync?user_id=1&platform=Bank&force=true")

    assert res_default.status_code == 200
    assert res_default.json()["force"] is False
    assert calls[0]["force_reparse"] is False

    assert res_force.status_code == 200
    assert res_force.json()["force"] is True
    assert calls[1]["force_reparse"] is True
    assert calls[1]["platform"] == "Bank"


def test_sync_reports_error_files_and_aborted_replace():
    client = TestClient(app)
    fake_results = [
        {"filename": "bad.pdf", "status": "error", "error": "unreadable pdf"},
    ]
    with patch("app.routers.users_ingest.ingest_directory", return_value=fake_results):
        res_non_force = client.post("/api/ingest/sync?user_id=1&force=false")
        res_force = client.post("/api/ingest/sync?user_id=1&force=true")

    assert res_non_force.status_code == 200
    assert res_non_force.json()["error_files"] == 1
    assert res_non_force.json()["imported_files"] == 0
    assert res_non_force.json()["aborted_replace"] is False

    assert res_force.status_code == 200
    assert res_force.json()["error_files"] == 1
    assert res_force.json()["aborted_replace"] is True


def test_app_startup_survives_ingest_error(caplog):
    import asyncio
    from app import main as main_mod

    async def _run():
        with (
            patch.object(main_mod, "init_db", return_value=None),
            patch.object(main_mod, "ensure_fx_rates_seeded", return_value=None),
            patch.object(main_mod, "ingest_directory", side_effect=RuntimeError("bad startup file")),
        ):
            async with main_mod.lifespan(app):
                pass

    with caplog.at_level("ERROR"):
        asyncio.run(_run())
    assert any("Startup directory ingest failed" in rec.message for rec in caplog.records)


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


def test_init_db_does_not_seed_default_user(monkeypatch):
    from app import db as db_mod

    executed_sql = []

    class _MockConn:
        def executescript(self, s):
            executed_sql.append(s)

        def execute(self, sql, params=None):
            executed_sql.append(sql)
            return _FakeRawCursor()

        def commit(self):
            pass

        def close(self):
            pass

    monkeypatch.setattr(db_mod, "get_connection", lambda: _MockConn())
    monkeypatch.setattr(db_mod, "apply_migrations", lambda conn: [])

    db_mod.init_db()
    assert not any("INSERT INTO users" in s for s in executed_sql)


def test_load_overview_holdings_cdsl_fallback_without_duplication():
    from app.routers.portfolio import _load_overview_holdings

    class _Cur:
        def __init__(self, rows=None, one=None):
            self._rows = rows or []
            self._one = one

        def fetchall(self):
            return self._rows

        def fetchone(self):
            return self._one

    # Case 1: Primary broker holdings exist -> CDSL_CAS must NOT be included
    class _ConnWithPrimary:
        def execute(self, sql, params=None):
            if "source_system IN ('Groww', 'Zerodha')" in sql:
                return _Cur(rows=[{"id": 1, "source_system": "Groww", "current_value": "1000"}])
            raise AssertionError(f"Unexpected fallback query when primary exists: {sql}")

    rows, used_fallback, dt = _load_overview_holdings(_ConnWithPrimary(), user_id=1)
    assert len(rows) == 1
    assert rows[0]["source_system"] == "Groww"
    assert used_fallback is False
    assert dt is None

    # Case 2: No primary holdings -> falls back ONLY to latest CDSL_CAS as_of_date
    class _ConnCdslOnly:
        def execute(self, sql, params=None):
            if "source_system IN ('Groww', 'Zerodha')" in sql:
                return _Cur(rows=[])
            if "SELECT MAX(as_of_date)" in sql:
                return _Cur(one={"latest_dt": "2026-11-30"})
            if "AND as_of_date = ?" in sql:
                assert params == (1, "2026-11-30")
                return _Cur(rows=[{"id": 10, "source_system": "CDSL_CAS", "as_of_date": "2026-11-30"}])
            raise AssertionError(f"Unexpected query: {sql}")

    rows, used_fallback, dt = _load_overview_holdings(_ConnCdslOnly(), user_id=1)
    assert len(rows) == 1
    assert rows[0]["id"] == 10
    assert used_fallback is True
    assert dt == "2026-11-30"


def test_frontend_sync_platform_options_match_statement_meta():
    import re
    from app.ingest import STATEMENT_META, _matches_scope

    app_tsx = Path(__file__).resolve().parents[2] / "frontend" / "src" / "App.tsx"
    text = app_tsx.read_text(encoding="utf-8")
    m = re.search(
        r"value=\{syncPlatform\}.*?<\/select>",
        text,
        re.DOTALL,
    )
    assert m, "Could not locate syncPlatform <select> in frontend/src/App.tsx"
    ui_platforms = set(re.findall(r'<option value="([^"]+)">', m.group(0))) - {"All"}
    backend_platforms = {plat for plat, _asset in STATEMENT_META.values()}

    # Every dropdown value must match a backend STATEMENT_META platform (catches "Bank Statement" vs "Bank")
    assert ui_platforms == backend_platforms
    assert _matches_scope("bank_statement", "Bank", "All") is True
    assert _matches_scope("bank_statement", "Bank Statement", "All") is False
