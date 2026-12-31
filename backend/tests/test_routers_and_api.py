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
    client = TestClient(app, base_url="http://127.0.0.1")
    res = client.get("/api/health")
    assert res.status_code == 200
    assert res.json() == {"status": "ok"}


def test_sync_defaults_to_non_destructive():
    client = TestClient(app, base_url="http://127.0.0.1")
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
    client = TestClient(app, base_url="http://127.0.0.1")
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

    client = TestClient(app, base_url="http://127.0.0.1")
    with patch("app.routers.us_epf.load_epf_entries", return_value=synthetic_summary["entries"]):
        res = client.get("/api/epf/eligibility?user_id=1&calculation_date=2026-12-01")
    assert res.status_code == 200
    data = res.json()
    timeline = data["service_summary"]["timeline"]
    assert len(timeline) == 2
    assert timeline[0]["member_id"] == "XXXXXXXXXXXXXXXXXX0001"
    assert timeline[0]["transferred_to_member_id"] == "XXXXXXXXXXXXXXXXXX0002"
    assert timeline[1]["member_id"] == "XXXXXXXXXXXXXXXXXX0002"
    # Raw old member_id matched transfer particulars so balance is NOT double-counted (15k+15k=30k, not 60k)
    assert data["balances"]["total_epf_balance"] == 30000.0
    # Verify POST endpoint also uses raw entries and masks response
    with patch("app.routers.us_epf.load_epf_entries", return_value=synthetic_summary["entries"]):
        res_post = client.post("/api/epf/eligibility", json={"user_id": 1, "calculation_date": "2026-12-01"})
    assert res_post.status_code == 200
    assert res_post.json()["balances"]["total_epf_balance"] == 30000.0
    assert res_post.json()["service_summary"]["timeline"][0]["member_id"] == "XXXXXXXXXXXXXXXXXX0001"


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


def test_load_current_holdings_cdsl_fallback_without_duplication():
    from app.foundation import load_current_holdings

    class _Cur:
        def __init__(self, rows=None, one=None):
            self._rows = rows or []
            self._one = one

        def fetchall(self):
            return self._rows

        def fetchone(self):
            return self._one

    # Case 1: Primary broker holdings exist -> CDSL_CAS must NOT be included;
    # Paytm_PDF Mutual Fund IS included when not mirrored in Groww External.
    class _ConnWithPrimary:
        def execute(self, sql, params=None):
            if "source_system IN ('Groww', 'Paytm_PDF', 'Zerodha')" in sql:
                return _Cur(
                    rows=[
                        {"id": 1, "source_system": "Groww", "asset_class": "Equity", "current_value": "1000"},
                        {
                            "id": 2,
                            "source_system": "Paytm_PDF",
                            "asset_class": "Mutual Fund",
                            "instrument_name": "Alpha Flexi Cap Direct Plan-Growth",
                            "current_value": "500",
                        },
                    ]
                )
            raise AssertionError(f"Unexpected fallback query when primary exists: {sql}")

    rows, used_fallback, dt = load_current_holdings(_ConnWithPrimary(), user_id=1)
    assert [r["id"] for r in rows] == [1, 2]
    assert used_fallback is False
    assert dt is None

    # Case 2: Groww External MF mirrors one Paytm_PDF MF -> deduplicated 1-to-1
    class _ConnWithOverlap:
        def execute(self, sql, params=None):
            if "FROM consolidated_transactions" in sql:
                return _Cur(rows=[])
            if "source_system IN ('Groww', 'Paytm_PDF', 'Zerodha')" in sql:
                return _Cur(
                    rows=[
                        {
                            "id": 1,
                            "source_system": "Groww",
                            "source_platform": "External",
                            "asset_class": "Mutual Fund",
                            "instrument_name": "Alpha Flexi Cap Fund Direct Growth",
                            "isin": "INF111111111",
                            "quantity": "100.0000",
                            "current_value": "1000",
                        },
                        {
                            "id": 2,
                            "source_system": "Paytm_PDF",
                            "source_platform": "Paytm Money",
                            "asset_class": "Mutual Fund",
                            "instrument_name": "Alpha Flexi Cap Direct Plan-Growth",
                            "isin": None,
                            "quantity": "100.0000",
                            "current_value": "1000",
                        },
                        {
                            "id": 3,
                            "source_system": "Paytm_PDF",
                            "source_platform": "Paytm Money",
                            "asset_class": "Mutual Fund",
                            "instrument_name": "Beta Mid Cap Direct Plan-Growth",
                            "isin": None,
                            "quantity": "50.0000",
                            "current_value": "600",
                        },
                        {
                            "id": 4,
                            "source_system": "Paytm_PDF",
                            "source_platform": "Paytm Money",
                            "asset_class": "Mutual Fund",
                            "instrument_name": "Alpha Flexi Cap Direct Plan-Growth",
                            "isin": None,
                            "quantity": "40.0000",
                            "current_value": "400",
                        },
                    ]
                )
            raise AssertionError(f"Unexpected query: {sql}")

    rows, used_fallback, dt = load_current_holdings(_ConnWithOverlap(), user_id=1)
    assert [r["id"] for r in rows] == [1, 3, 4]
    assert used_fallback is False
    assert dt is None

    # Case 2b: Real-world naming differences, abbreviations, compounds, folio enrichment,
    # variant safety (Direct vs Regular, Growth vs IDCW), and distinct scheme safety
    class _ConnRealWorldMf:
        def execute(self, sql, params=None):
            if "FROM consolidated_transactions" in sql:
                return _Cur(
                    rows=[
                        {"instrument_name": "Gamma Index Direct-Growth", "folio_no": "7777777/01"},
                        {"instrument_name": "Delta Large Cap Direct Plan-Growth", "folio_no": "8888888/02"},
                    ]
                )
            if "source_system IN ('Groww', 'Paytm_PDF', 'Zerodha')" in sql:
                return _Cur(
                    rows=[
                        # Abbreviations + compounds + &/and
                        {
                            "id": 101, "source_system": "Groww", "source_platform": "External",
                            "asset_class": "Mutual Fund", "isin": None, "folio_no": "1001/01",
                            "instrument_name": "ICICI Prudential Bluechip Fund Direct Growth",
                            "quantity": "120.5000", "current_value": "12000",
                        },
                        {
                            "id": 201, "source_system": "Paytm_PDF", "source_platform": "Paytm Money",
                            "asset_class": "Mutual Fund", "isin": None, "folio_no": None,
                            "instrument_name": "ICICI Pru Blue Chip Direct Plan-Growth",
                            "quantity": "120.5000", "current_value": "12000",
                        },
                        {
                            "id": 102, "source_system": "Groww", "source_platform": "External",
                            "asset_class": "Mutual Fund", "isin": None, "folio_no": "1002/01",
                            "instrument_name": "Aditya Birla Sun Life Midcap Fund Direct Growth",
                            "quantity": "80.0000", "current_value": "8000",
                        },
                        {
                            "id": 202, "source_system": "Paytm_PDF", "source_platform": "Paytm Money",
                            "asset_class": "Mutual Fund", "isin": None, "folio_no": None,
                            "instrument_name": "ABSL Mid-Cap Direct-Growth",
                            "quantity": "80.0000", "current_value": "8000",
                        },
                        # Enriched folio matches even with truncated name
                        {
                            "id": 103, "source_system": "Groww", "source_platform": "External",
                            "asset_class": "Mutual Fund", "isin": None, "folio_no": "7777777/09",
                            "instrument_name": "Gamma Nifty 50 Index Fund Direct Growth",
                            "quantity": "40.0000", "current_value": "4000",
                        },
                        {
                            "id": 203, "source_system": "Paytm_PDF", "source_platform": "Paytm Money",
                            "asset_class": "Mutual Fund", "isin": None, "folio_no": None,
                            "instrument_name": "Gamma Index Direct-Growth",
                            "quantity": "40.2000", "current_value": "4020",
                        },
                        # Conflicting folio -> MUST KEEP both
                        {
                            "id": 104, "source_system": "Groww", "source_platform": "External",
                            "asset_class": "Mutual Fund", "isin": None, "folio_no": "9999999/01",
                            "instrument_name": "Delta Large Cap Fund Direct Growth",
                            "quantity": "25.0000", "current_value": "2500",
                        },
                        {
                            "id": 204, "source_system": "Paytm_PDF", "source_platform": "Paytm Money",
                            "asset_class": "Mutual Fund", "isin": None, "folio_no": None,
                            "instrument_name": "Delta Large Cap Direct Plan-Growth",
                            "quantity": "25.0000", "current_value": "2500",
                        },
                        # Variant conflict (Direct vs Regular) -> MUST KEEP both
                        {
                            "id": 105, "source_system": "Groww", "source_platform": "External",
                            "asset_class": "Mutual Fund", "isin": None, "folio_no": "5001/01",
                            "instrument_name": "Omega Value Fund Regular Growth",
                            "quantity": "30.0000", "current_value": "3000",
                        },
                        {
                            "id": 205, "source_system": "Paytm_PDF", "source_platform": "Paytm Money",
                            "asset_class": "Mutual Fund", "isin": None, "folio_no": None,
                            "instrument_name": "Omega Value Direct Plan-Growth",
                            "quantity": "30.0000", "current_value": "3000",
                        },
                        # Groww-native (non-External) MF with same scheme name -> MUST KEEP both
                        {
                            "id": 106, "source_system": "Groww", "source_platform": "Groww",
                            "asset_class": "Mutual Fund", "isin": None, "folio_no": "6001/01",
                            "instrument_name": "Zeta Small Cap Fund Direct Growth",
                            "quantity": "10.0000", "current_value": "1000",
                        },
                        {
                            "id": 206, "source_system": "Paytm_PDF", "source_platform": "Paytm Money",
                            "asset_class": "Mutual Fund", "isin": None, "folio_no": None,
                            "instrument_name": "Zeta Smallcap Direct Plan-Growth",
                            "quantity": "10.0000", "current_value": "1000",
                        },
                        # Same AMC different cap fund -> MUST KEEP both
                        {
                            "id": 107, "source_system": "Groww", "source_platform": "External",
                            "asset_class": "Mutual Fund", "isin": None, "folio_no": "7001/01",
                            "instrument_name": "Nova Small Cap Fund Direct Growth",
                            "quantity": "15.0000", "current_value": "1500",
                        },
                        {
                            "id": 207, "source_system": "Paytm_PDF", "source_platform": "Paytm Money",
                            "asset_class": "Mutual Fund", "isin": None, "folio_no": None,
                            "instrument_name": "Nova Mid Cap Direct Plan-Growth",
                            "quantity": "15.0000", "current_value": "1500",
                        },
                    ]
                )
            raise AssertionError(f"Unexpected query: {sql}")

    rows, used_fallback, dt = load_current_holdings(_ConnRealWorldMf(), user_id=1)
    kept_ids = {r["id"] for r in rows}
    # 201, 202, 203 deduplicated; 204 (different folio), 205 (Direct vs Regular),
    # 206 (Groww-native), 207 (Small vs Mid) all preserved
    assert kept_ids == {101, 102, 103, 104, 105, 106, 107, 204, 205, 206, 207}
    assert used_fallback is False
    assert dt is None

    # Case 3: No primary holdings -> falls back ONLY to latest CDSL_CAS as_of_date
    class _ConnCdslOnly:
        def execute(self, sql, params=None):
            if "source_system IN ('Groww', 'Paytm_PDF', 'Zerodha')" in sql:
                return _Cur(rows=[])
            if "SELECT MAX(as_of_date)" in sql:
                return _Cur(one={"latest_dt": "2026-11-30"})
            if "AND as_of_date = ?" in sql:
                assert params == (1, "2026-11-30")
                return _Cur(rows=[{"id": 10, "source_system": "CDSL_CAS", "as_of_date": "2026-11-30"}])
            raise AssertionError(f"Unexpected query: {sql}")

    rows, used_fallback, dt = load_current_holdings(_ConnCdslOnly(), user_id=1)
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


def test_delete_salary_record_removes_orphaned_managed_pdf_only_when_last(tmp_path):
    from app.salary.service import delete_salary_record, remove_managed_file

    data_dir = tmp_path / "data"
    user_dir = data_dir / "users" / "sample_user" / "salary"
    user_dir.mkdir(parents=True)
    pdf_path = user_dir / "payslip_sample.pdf"
    pdf_path.write_bytes(b"%PDF-1.4 sample")

    outside_file = tmp_path / "outside.pdf"
    outside_file.write_bytes(b"%PDF-1.4 keep")

    class _Cur:
        def __init__(self, row=None):
            self._row = row

        def fetchone(self):
            return self._row

    class _Conn:
        def __init__(self, remaining_records, other_refs=0):
            self.remaining_records = remaining_records
            self.other_refs = other_refs
            self.deleted_sf = False

        def execute(self, sql, _params=None):
            q = " ".join(sql.split()).upper()
            if q.startswith("SELECT ID, SOURCE_FILE_ID FROM SALARY_RECORDS"):
                return _Cur({"id": 1, "source_file_id": 99})
            if q.startswith("DELETE FROM SALARY_RECORDS"):
                return _Cur()
            if "SELECT COUNT(*) AS CNT FROM SALARY_RECORDS" in q:
                return _Cur({"cnt": self.remaining_records})
            if "SELECT FILE_PATH FROM SOURCE_FILES" in q:
                return _Cur({"file_path": str(pdf_path)})
            if q.startswith("DELETE FROM SOURCE_FILES"):
                self.deleted_sf = True
                return _Cur()
            if "SELECT COUNT(*) AS CNT FROM SOURCE_FILES WHERE FILE_PATH" in q:
                return _Cur({"cnt": self.other_refs})
            raise AssertionError(f"Unexpected SQL: {sql}")

    # Case 1: another salary record still references this PDF -> keep source_files & PDF
    orphans_shared = []
    conn_shared = _Conn(remaining_records=1)
    assert delete_salary_record(conn_shared, 1, 1, orphaned_paths=orphans_shared) is True
    assert conn_shared.deleted_sf is False
    assert orphans_shared == []

    # Case 2: last salary record, but another source_files row still points to same path
    orphans_ref = []
    conn_ref = _Conn(remaining_records=0, other_refs=1)
    assert delete_salary_record(conn_ref, 1, 1, orphaned_paths=orphans_ref) is True
    assert conn_ref.deleted_sf is True
    assert orphans_ref == []

    # Case 3: truly orphaned -> collected and deleted safely inside data/users/
    orphans_last = []
    conn_last = _Conn(remaining_records=0, other_refs=0)
    assert delete_salary_record(conn_last, 1, 1, orphaned_paths=orphans_last) is True
    assert orphans_last == [str(pdf_path)]
    assert remove_managed_file(str(outside_file), data_dir) is False
    assert outside_file.exists()
    assert remove_managed_file(str(pdf_path), data_dir) is True
    assert not pdf_path.exists()


def test_remove_salary_record_api_deletes_file_after_commit(tmp_path):
    from app.routers import salary as salary_router

    data_dir = tmp_path / "data"
    pdf_path = data_dir / "users" / "sample_user" / "salary" / "slip.pdf"
    pdf_path.parent.mkdir(parents=True)
    pdf_path.write_bytes(b"%PDF-1.4")

    events = []

    class _Conn:
        def commit(self):
            assert pdf_path.exists(), "File must not be deleted before DB commit"
            events.append("COMMIT")

        def close(self):
            events.append("CLOSE")

    def _fake_delete(_conn, user_id, record_id, orphaned_paths=None):
        events.append("DELETE_DB")
        orphaned_paths.append(str(pdf_path))
        return True

    with (
        patch.object(salary_router, "DATA_DIR", data_dir),
        patch.object(salary_router, "get_connection", return_value=_Conn()),
        patch.object(salary_router, "delete_salary_record", side_effect=_fake_delete),
    ):
        res = TestClient(app, base_url="http://127.0.0.1").delete("/api/users/1/salary/records/7")

    assert res.status_code == 200
    assert res.json() == {"deleted": True, "deleted_files": 1}
    assert events == ["DELETE_DB", "COMMIT", "CLOSE"]
    assert not pdf_path.exists()


def test_hashed_dest_path_avoids_overwrite_and_preserves_parser_prefix(tmp_path):
    from app.routers.users_ingest import _hashed_dest_path

    p1 = _hashed_dest_path(tmp_path, "ACME_rsu.csv", "abcdef1234567890")
    p2 = _hashed_dest_path(tmp_path, "ACME_rsu.csv", "9999998888880000")
    p_same = _hashed_dest_path(tmp_path, "ACME_rsu.csv", "abcdef1234567890")
    p_trav = _hashed_dest_path(tmp_path, "../../evil.pdf", "1234567890abcdef")

    assert p1.name == "ACME_rsu__abcdef123456.csv"
    assert p2.name == "ACME_rsu__999999888888.csv"
    assert p1 != p2
    assert p1 == p_same
    assert p1.name.startswith("ACME_")
    assert p_trav.parent == tmp_path
    assert p_trav.name == "evil__1234567890ab.pdf"
    # Idempotent if already suffixed with the same short hash
    assert _hashed_dest_path(tmp_path, p1.name, "abcdef1234567890") == p1


def test_commit_staged_upload_keeps_both_versions_with_same_filename(tmp_path):
    from app.routers import users_ingest as ui_mod

    data_dir = tmp_path / "data"
    batch_id = "abcdef0123456789"
    staging_dir = data_dir / "users" / "sample_user" / "_staging" / batch_id
    staging_dir.mkdir(parents=True)
    staged_file = staging_dir / "statement.csv"
    staged_file.write_bytes(b"new-version-content")

    dest_dir = data_dir / "users" / "sample_user" / "Bank"
    dest_dir.mkdir(parents=True)
    existing_old = dest_dir / "statement__111111111111.csv"
    existing_old.write_bytes(b"old-version-content")

    saved_paths = []

    class _Conn:
        def __init__(self):
            self.committed = False
            self.rolled_back = False

        def commit(self):
            self.committed = True

        def rollback(self):
            self.rolled_back = True

        def close(self):
            return None

    def _fake_persist(_c, _u, fp, _fh, _p, _ls, _ok, commit=True, **_kwargs):
        assert commit is False
        saved_paths.append(fp)
        return {"filename": fp.name, "status": "imported"}

    payload = {
        "batch_id": batch_id,
        "platform": "Bank",
        "approved_files": [
            {
                "filename": "statement.csv",
                "statement_type": "bank_statement",
                "holdings": [],
                "transactions": [],
                "fund_ledger": [],
                "us_lots": [],
                "bank_transactions": [],
                "epf_entries": [],
            }
        ],
    }
    with (
        patch.object(ui_mod, "DATA_DIR", data_dir),
        patch.object(ui_mod, "get_user_slug", return_value="sample_user"),
        patch.object(ui_mod, "get_connection", return_value=_Conn()),
        patch.object(ui_mod, "_load_existing_dedup_sets", return_value=(set(), set())),
        patch.object(ui_mod, "persist_parsed_statement", side_effect=_fake_persist),
        patch.object(ui_mod, "reconcile_paytm_demat_cost_basis", return_value=None),
    ):
        res = TestClient(app, base_url="http://127.0.0.1").post("/api/users/1/upload/commit", json=payload)

    assert res.status_code == 200
    assert res.json()["imported_files"] == 1
    assert existing_old.exists()
    assert existing_old.read_bytes() == b"old-version-content"
    assert len(saved_paths) == 1
    assert saved_paths[0] != existing_old
    assert saved_paths[0].exists()
    assert saved_paths[0].name.startswith("statement__")
    assert saved_paths[0].name.endswith(".csv")


def test_upload_preview_surfaces_warning_for_invalid_symbol_overrides(tmp_path, caplog):
    from app.routers import users_ingest as ui_mod

    data_dir = tmp_path / "data"
    with (
        patch.object(ui_mod, "DATA_DIR", data_dir),
        patch.object(ui_mod, "get_user_slug", return_value="sample_user"),
        caplog.at_level("WARNING"),
    ):
        res = TestClient(app, base_url="http://127.0.0.1").post(
            "/api/users/1/upload/preview",
            data={"platform": "Auto", "symbol_overrides": "{not-valid-json"},
            files=[("files", ("bad.exe", b"nope", "application/octet-stream"))],
        )

    assert res.status_code == 200
    body = res.json()
    assert len(body["warnings"]) == 1
    assert "symbol_overrides" in body["warnings"][0]
    assert any("symbol_overrides" in rec.message for rec in caplog.records)


def test_verify_running_balance_bank_and_ledger_orientations():
    from app.ingest import verify_running_balance

    # Valid chronological bank statement (1000 -> 1500 -> 1300)
    chron_ok = [
        {"bank_name": "HDFC", "transaction_date": "2025-06-01", "debit": "0", "credit": "500.00", "balance": "1500.00"},
        {"bank_name": "HDFC", "transaction_date": "2025-06-02", "debit": "200.00", "credit": "0", "balance": "1300.00"},
    ]
    res_ok = verify_running_balance(chron_ok, "Bank Statement", "bank_name")
    assert len(res_ok) == 1
    assert res_ok[0]["ok"] is True
    assert res_ok[0]["orientation"] == "chronological"
    assert res_ok[0]["opening_balance"] == 1000.0
    assert res_ok[0]["closing_balance"] == 1300.0
    assert res_ok[0]["diff"] == 0.0

    # Valid reverse-chronological broker fund ledger (Groww style)
    rev_ok = list(reversed([
        {"source_platform": "Groww", "transaction_date": "2025-06-01", "debit": "0", "credit": "10000.00", "balance": "10000.00"},
        {"source_platform": "Groww", "transaction_date": "2025-06-02", "debit": "3500.00", "credit": "0", "balance": "6500.00"},
        {"source_platform": "Groww", "transaction_date": "2025-06-03", "debit": "0", "credit": "500.00", "balance": "7000.00"},
    ]))
    res_rev = verify_running_balance(rev_ok, "Broker Fund Ledger", "source_platform")
    assert res_rev[0]["ok"] is True
    assert res_rev[0]["orientation"] == "reverse_chronological"
    assert res_rev[0]["diff"] == 0.0

    # Broken running balance (missing/corrupted row)
    broken = [
        {"bank_name": "HDFC", "transaction_date": "2025-06-01", "debit": "0", "credit": "500.00", "balance": "1500.00"},
        {"bank_name": "HDFC", "transaction_date": "2025-06-02", "debit": "200.00", "credit": "0", "balance": "1250.00"},
    ]
    res_bad = verify_running_balance(broken, "Bank Statement", "bank_name")
    assert res_bad[0]["ok"] is False
    assert res_bad[0]["diff"] == -50.0
    assert res_bad[0]["mismatch_count"] == 1
    assert res_bad[0]["samples"]


def test_preview_staged_file_warns_on_bank_balance_mismatch(tmp_path):
    from app import ingest as ingest_mod

    bad_csv = tmp_path / "hdfc_mismatch.csv"
    bad_csv.write_text(
        "Date,Narration,Ref No,Debit,Credit,Balance\n"
        "01/06/2025,SALARY,R1,0,10000,10000\n"
        "02/06/2025,TRANSFER,R2,2000,0,7500\n",
        encoding="utf-8",
    )

    class _Cur:
        def fetchone(self):
            return None

    class _Conn:
        def execute(self, _sql, _params=()):
            return _Cur()

        def close(self):
            return None

    with patch.object(ingest_mod, "get_connection", return_value=_Conn()):
        preview = ingest_mod.preview_staged_file(bad_csv, user_id=1)

    assert len(preview["balance_checks"]) == 1
    assert preview["balance_checks"][0]["ok"] is False
    assert preview["balance_checks"][0]["diff"] == -500.0
    assert any("balance mismatch" in w.lower() for w in preview["warnings"])
