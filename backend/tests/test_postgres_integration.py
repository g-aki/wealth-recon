"""Real PostgreSQL integration tests covering schema, uploads, dedup, sync, DQ, salary cleanup, and analytics.

Activated only when TEST_DATABASE_URL points to a dedicated disposable database
(never touches wealth_recon_db). In CI, REQUIRE_PG_TESTS=1 enforces execution.
"""

from __future__ import annotations

from datetime import date, timedelta
import os
from pathlib import Path
import shutil
import sys
from unittest.mock import patch
from urllib.parse import urlparse

from fastapi.testclient import TestClient
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

TEST_DATABASE_URL = os.getenv("TEST_DATABASE_URL", "").strip()
REQUIRE_PG_TESTS = os.getenv("REQUIRE_PG_TESTS", "").strip() == "1"

if not TEST_DATABASE_URL:
    if REQUIRE_PG_TESTS:
        raise RuntimeError("REQUIRE_PG_TESTS=1 is set but TEST_DATABASE_URL is missing.")
    pytest.skip("Set TEST_DATABASE_URL to run PostgreSQL integration tests", allow_module_level=True)

_parsed_url = urlparse(TEST_DATABASE_URL)
_db_name = (_parsed_url.path or "").lstrip("/")
if _db_name == "wealth_recon_db":
    raise RuntimeError(
        "Refusing to run destructive integration tests against 'wealth_recon_db'. "
        "Point TEST_DATABASE_URL to a dedicated disposable database."
    )

from app import db as db_mod  # noqa: E402
from app import fx_rates as fx_mod  # noqa: E402
from app import ingest as ingest_mod  # noqa: E402
from app.data_quality import get_data_completeness_summary, run_data_quality_scan  # noqa: E402
from app.main import app  # noqa: E402
from app.parsers.base import ParsedStatement  # noqa: E402
from app.routers import salary as salary_router  # noqa: E402
from app.routers import users_ingest as ui_router  # noqa: E402


@pytest.fixture(scope="module")
def pg_data_dir(tmp_path_factory):
    """Redirect all DB calls and managed file storage to the isolated test DB + temp dir."""
    data_dir = tmp_path_factory.mktemp("pg_data")
    prev_url = db_mod.DATABASE_URL
    prev_pool = db_mod._POOL
    prev_fx_seeded = fx_mod._FX_SEEDED
    prev_ingest_dir = ingest_mod.DATA_DIR
    prev_ui_dir = ui_router.DATA_DIR
    prev_sal_dir = salary_router.DATA_DIR

    db_mod.DATABASE_URL = TEST_DATABASE_URL
    db_mod._POOL = None
    fx_mod._FX_SEEDED = False
    fx_mod._FX_SEEDED_MODES.discard("primary")
    ingest_mod.DATA_DIR = data_dir
    ui_router.DATA_DIR = data_dir
    salary_router.DATA_DIR = data_dir

    db_mod.init_db()
    _conn = db_mod.get_connection()
    try:
        _conn.execute("TRUNCATE TABLE fx_rates")
        _conn.commit()
    finally:
        _conn.close()
    fx_mod.ensure_fx_rates_seeded(force=True)

    yield data_dir

    try:
        if db_mod._POOL is not None and not db_mod._POOL.closed:
            db_mod._POOL.closeall()
    finally:
        db_mod.DATABASE_URL = prev_url
        db_mod._POOL = prev_pool
        fx_mod._FX_SEEDED = prev_fx_seeded
        ingest_mod.DATA_DIR = prev_ingest_dir
        ui_router.DATA_DIR = prev_ui_dir
        salary_router.DATA_DIR = prev_sal_dir


@pytest.fixture()
def pg_user(pg_data_dir):
    """Truncate user-scoped tables before each test and create one clean synthetic user."""
    conn = db_mod.get_connection()
    try:
        conn.executescript(
            """
            TRUNCATE TABLE
                salary_components,
                salary_records,
                salary_employers,
                data_quality_issues,
                corporate_actions,
                epf_passbook_entries,
                bank_transactions,
                us_stock_lots,
                broker_fund_ledger,
                consolidated_transactions,
                consolidated_holdings,
                source_files,
                users
            RESTART IDENTITY CASCADE;
            """
        )
        cur = conn.execute(
            "INSERT INTO users (name, slug, email) VALUES (?, ?, ?)",
            ("Sample Tester", "sample-tester", "tester@example.com"),
        )
        user_id = cur.lastrowid
        conn.commit()
    finally:
        conn.close()

    user_root = pg_data_dir / "users" / "sample-tester"
    if user_root.exists():
        shutil.rmtree(user_root)
    user_root.mkdir(parents=True, exist_ok=True)
    return user_id


def test_init_db_migrations_and_fx_seed_idempotent(pg_data_dir):
    db_mod.init_db()
    conn = db_mod.get_connection()
    try:
        mig_rows = conn.execute("SELECT version FROM schema_migrations").fetchall()
        assert any(r["version"] == "0001_baseline_schema.sql" for r in mig_rows)
        fx_cnt = conn.execute("SELECT COUNT(*) AS cnt FROM fx_rates WHERE currency = 'USD'").fetchone()["cnt"]
        assert int(fx_cnt) > 100
    finally:
        conn.close()


def test_upload_commit_hashed_filenames_and_ledger_dedup(pg_data_dir, pg_user):
    client = TestClient(app, base_url="http://127.0.0.1")

    batch_1 = "a1b2c3d4e5f60708"
    sdir_1 = pg_data_dir / "users" / "sample-tester" / "_staging" / batch_1
    sdir_1.mkdir(parents=True)
    (sdir_1 / "ledger.csv").write_text("batch-1-ledger", encoding="utf-8")

    payload_1 = {
        "batch_id": batch_1,
        "platform": "Groww",
        "approved_files": [
            {
                "filename": "ledger.csv",
                "statement_type": "groww_fund_ledger",
                "holdings": [],
                "transactions": [],
                "fund_ledger": [
                    {
                        "source_platform": "Groww",
                        "transaction_date": "2025-06-10",
                        "transaction_type": "DEPOSIT",
                        "narration": "UPI DEPOSIT",
                        "debit": "0.00",
                        "credit": "5000.00",
                        "balance": "5000.00",
                    }
                ],
                "us_lots": [],
                "bank_transactions": [],
                "epf_entries": [],
            }
        ],
    }
    res_1 = client.post(f"/api/users/{pg_user}/upload/commit", json=payload_1)
    assert res_1.status_code == 200
    assert res_1.json()["imported_files"] == 1

    # Second upload reuses the SAME filename with different content & overlapping row (mixed float/str types)
    batch_2 = "1122334455667788"
    sdir_2 = pg_data_dir / "users" / "sample-tester" / "_staging" / batch_2
    sdir_2.mkdir(parents=True)
    (sdir_2 / "ledger.csv").write_text("batch-2-ledger-overlapping", encoding="utf-8")

    payload_2 = {
        "batch_id": batch_2,
        "platform": "Groww",
        "approved_files": [
            {
                "filename": "ledger.csv",
                "statement_type": "groww_fund_ledger",
                "holdings": [],
                "transactions": [],
                "fund_ledger": [
                    {
                        "source_platform": "Groww",
                        "transaction_date": "2025-06-10",
                        "transaction_type": "DEPOSIT",
                        "narration": "UPI DEPOSIT",
                        "debit": 0,
                        "credit": 5000.0,
                        "balance": "5000",
                    },
                    {
                        "source_platform": "Groww",
                        "transaction_date": "2025-06-12",
                        "transaction_type": "DEPOSIT",
                        "narration": "UPI DEPOSIT 2",
                        "debit": "0.00",
                        "credit": "2000.00",
                        "balance": "7000.00",
                    },
                ],
                "us_lots": [],
                "bank_transactions": [],
                "epf_entries": [],
            }
        ],
    }
    res_2 = client.post(f"/api/users/{pg_user}/upload/commit", json=payload_2)
    assert res_2.status_code == 200
    assert res_2.json()["imported_files"] == 1

    stored_files = sorted((pg_data_dir / "users" / "sample-tester" / "Groww").glob("ledger__*.csv"))
    assert len(stored_files) == 2

    conn = db_mod.get_connection()
    try:
        rows = conn.execute(
            "SELECT narration, credit FROM broker_fund_ledger WHERE user_id = ? ORDER BY transaction_date",
            (pg_user,),
        ).fetchall()
        assert len(rows) == 2
        assert [r["narration"] for r in rows] == ["UPI DEPOSIT", "UPI DEPOSIT 2"]
    finally:
        conn.close()


def test_sync_non_destructive_scoped_force_and_rollback(pg_data_dir, pg_user):
    client = TestClient(app, base_url="http://127.0.0.1")
    user_root = pg_data_dir / "users" / "sample-tester"
    groww_dir = user_root / "Groww"
    bank_dir = user_root / "Bank"
    groww_dir.mkdir(parents=True, exist_ok=True)
    bank_dir.mkdir(parents=True, exist_ok=True)
    groww_file = groww_dir / "groww_ledger.csv"
    bank_file = bank_dir / "bank_stmt.csv"
    groww_file.write_text("groww-v1", encoding="utf-8")
    bank_file.write_text("bank-v1", encoding="utf-8")

    def _fake_parse(path: Path) -> ParsedStatement:
        if path.name == "groww_ledger.csv":
            return ParsedStatement(
                statement_type="groww_fund_ledger",
                fund_ledger=[
                    {
                        "source_platform": "Groww",
                        "transaction_date": "2025-07-01",
                        "transaction_type": "DEPOSIT",
                        "narration": "GROWW DEPOSIT",
                        "debit": "0.00",
                        "credit": "1000.00",
                        "balance": "1000.00",
                    }
                ],
            )
        if path.name == "bank_stmt.csv":
            return ParsedStatement(
                statement_type="bank_statement",
                bank_transactions=[
                    {
                        "bank_name": "SAMPLE_BANK",
                        "transaction_date": "2025-07-01",
                        "narration": "INITIAL BANK ROW",
                        "reference_no": "REF1",
                        "debit": "1000.00",
                        "credit": "0.00",
                        "balance": "9000.00",
                        "category": "BROKER_TRANSFER",
                        "matched_platform": "Groww",
                    }
                ],
            )
        raise ValueError(f"Unexpected file: {path.name}")

    # Initial non-force sync imports both files
    with patch.object(ingest_mod, "_parse_any_file", side_effect=_fake_parse):
        res_init = client.post(f"/api/ingest/sync?user_id={pg_user}")
    assert res_init.status_code == 200
    assert res_init.json()["force"] is False
    assert res_init.json()["imported_files"] == 2

    # Default sync again skips both (non-destructive)
    with patch.object(ingest_mod, "_parse_any_file", side_effect=AssertionError("Should not re-parse")):
        res_noop = client.post(f"/api/ingest/sync?user_id={pg_user}")
    assert res_noop.status_code == 200
    assert res_noop.json()["imported_files"] == 0

    # Scoped force sync for Bank skips Groww without parsing and replaces Bank only
    def _parse_bank_only(path: Path) -> ParsedStatement:
        if path.name == "groww_ledger.csv":
            raise AssertionError("Out-of-scope Groww file must not be parsed")
        return _fake_parse(path)

    with patch.object(ingest_mod, "_parse_any_file", side_effect=_parse_bank_only):
        res_bank = client.post(f"/api/ingest/sync?user_id={pg_user}&platform=Bank&force=true")
    assert res_bank.status_code == 200
    assert res_bank.json()["imported_files"] == 1
    assert res_bank.json()["error_files"] == 0

    # Force sync with a parse error aborts BEFORE deleting existing Groww data
    def _parse_fail_groww(path: Path) -> ParsedStatement:
        if path.name == "groww_ledger.csv":
            raise ValueError("simulated corrupt groww file")
        return _fake_parse(path)

    with patch.object(ingest_mod, "_parse_any_file", side_effect=_parse_fail_groww):
        res_abort = client.post(f"/api/ingest/sync?user_id={pg_user}&platform=Groww&force=true")
    assert res_abort.status_code == 200
    assert res_abort.json()["aborted_replace"] is True
    assert res_abort.json()["error_files"] == 1

    conn = db_mod.get_connection()
    try:
        cnt_groww = conn.execute(
            "SELECT COUNT(*) AS cnt FROM broker_fund_ledger WHERE user_id = ?", (pg_user,)
        ).fetchone()["cnt"]
        assert int(cnt_groww) == 1
    finally:
        conn.close()

    # Force sync with mid-transaction DB failure rolls back DELETE completely
    def _boom_persist(*_a, **_kw):
        raise RuntimeError("simulated db error after delete")

    with (
        patch.object(ingest_mod, "_parse_any_file", side_effect=_fake_parse),
        patch.object(ingest_mod, "persist_parsed_statement", side_effect=_boom_persist),
    ):
        with pytest.raises(RuntimeError, match="simulated db error"):
            ingest_mod.ingest_directory(force_reparse=True, platform="Groww", user_id=pg_user)

    conn = db_mod.get_connection()
    try:
        cnt_after_rb = conn.execute(
            "SELECT COUNT(*) AS cnt FROM broker_fund_ledger WHERE user_id = ?", (pg_user,)
        ).fetchone()["cnt"]
        assert int(cnt_after_rb) == 1
    finally:
        conn.close()


def test_data_quality_scan_lifecycle_real_postgres(pg_data_dir, pg_user):
    conn = db_mod.get_connection()
    try:
        sf_id = conn.execute(
            """
            INSERT INTO source_files (user_id, filename, file_path, statement_type, file_hash, rows_parsed)
            VALUES (?, 'h.csv', '/tmp/h.csv', 'groww_stocks_holdings', 'hash_dq_1', 1)
            """,
            (pg_user,),
        ).lastrowid
        # Invalid holding (quantity <= 0) triggers DQ_INVALID_QTY
        holding_id = conn.execute(
            """
            INSERT INTO consolidated_holdings (
                user_id, source_file_id, source_system, asset_class, instrument_name,
                source_platform, quantity, invested_value, current_value, unrealized_pnl
            ) VALUES (?, ?, 'Groww', 'Equity', 'ZERO CO', 'Groww', 0, 1000, 0, -1000)
            """,
            (pg_user, sf_id),
        ).lastrowid
        conn.execute(
            """
            INSERT INTO corporate_actions (
                user_id, instrument_name, action_type, ex_date, status, source
            ) VALUES (?, 'SAMPLE CO', 'SPLIT', '2025-05-01', 'PENDING_APPROVAL', 'MANUAL')
            """,
            (pg_user,),
        )
        # Salary-managed anomaly row in shared data_quality_issues table
        conn.execute(
            """
            INSERT INTO data_quality_issues (
                user_id, issue_key, rule_id, severity, category, title, description, status
            ) VALUES (?, 'SAL:TEST:ACME:2025-05', 'SAL_TEST', 'MEDIUM', 'SALARY', 'Sal', 'Desc', 'OPEN')
            """,
            (pg_user,),
        )
        conn.commit()

        run_data_quality_scan(conn, pg_user)
        conn.commit()

        comp = get_data_completeness_summary(conn, pg_user)
        assert comp["pending_corporate_actions_count"] == 1
        assert comp["completeness_status"] == "ATTENTION_NEEDED"

        dq_rows = conn.execute(
            "SELECT id, rule_id, status FROM data_quality_issues WHERE user_id = ?", (pg_user,)
        ).fetchall()
        by_rule = {r["rule_id"]: r for r in dq_rows}
        assert by_rule["DQ_INVALID_QTY_OR_PRICE"]["status"] == "OPEN"
        assert by_rule["SAL_TEST"]["status"] == "OPEN"

        # Resolve invalid holding manually -> re-scan must NOT reopen it
        conn.execute(
            "UPDATE data_quality_issues SET status = 'RESOLVED' WHERE id = ?",
            (by_rule["DQ_INVALID_QTY_OR_PRICE"]["id"],),
        )
        conn.commit()
        run_data_quality_scan(conn, pg_user)
        conn.commit()

        st_after = conn.execute(
            "SELECT status FROM data_quality_issues WHERE id = ?",
            (by_rule["DQ_INVALID_QTY_OR_PRICE"]["id"],),
        ).fetchone()["status"]
        assert st_after == "RESOLVED"

        # Now switch to OPEN, then fix holding -> auto-closes
        conn.execute(
            "UPDATE data_quality_issues SET status = 'OPEN' WHERE id = ?",
            (by_rule["DQ_INVALID_QTY_OR_PRICE"]["id"],),
        )
        conn.execute(
            "UPDATE consolidated_holdings SET quantity = 10 WHERE id = ?",
            (holding_id,),
        )
        conn.commit()
        run_data_quality_scan(conn, pg_user)
        conn.commit()

        refreshed = conn.execute(
            "SELECT rule_id, status, resolution_notes FROM data_quality_issues WHERE user_id = ?",
            (pg_user,),
        ).fetchall()
        ref_by_rule = {r["rule_id"]: r for r in refreshed}
        assert ref_by_rule["DQ_INVALID_QTY_OR_PRICE"]["status"] == "RESOLVED"
        assert "Auto-resolved" in (ref_by_rule["DQ_INVALID_QTY_OR_PRICE"]["resolution_notes"] or "")
        assert ref_by_rule["SAL_TEST"]["status"] == "OPEN"
    finally:
        conn.close()


def test_delete_salary_record_removes_pdf_only_when_last_real_pg(pg_data_dir, pg_user):
    client = TestClient(app, base_url="http://127.0.0.1")
    sal_dir = pg_data_dir / "users" / "sample-tester" / "salary"
    sal_dir.mkdir(parents=True)
    pdf_path = sal_dir / "multi_slip.pdf"
    pdf_path.write_bytes(b"%PDF-1.4 synthetic payslip")

    conn = db_mod.get_connection()
    try:
        emp_id = conn.execute(
            "INSERT INTO salary_employers (user_id, employer_name) VALUES (?, 'Sample Corp')",
            (pg_user,),
        ).lastrowid
        sf_id = conn.execute(
            """
            INSERT INTO source_files (user_id, filename, file_path, statement_type, file_hash, rows_parsed)
            VALUES (?, 'multi_slip.pdf', ?, 'salary_payslip', 'hash_sal_1', 2)
            """,
            (pg_user, str(pdf_path)),
        ).lastrowid
        r1 = conn.execute(
            """
            INSERT INTO salary_records (
                user_id, employer_id, source_file_id, pay_period, payslip_month, payslip_year,
                parser_name, parser_version, format_id
            ) VALUES (?, ?, ?, '2025-04', 4, 2025, 'test_parser', '1.0', 'fmt_v1')
            """,
            (pg_user, emp_id, sf_id),
        ).lastrowid
        r2 = conn.execute(
            """
            INSERT INTO salary_records (
                user_id, employer_id, source_file_id, pay_period, payslip_month, payslip_year,
                parser_name, parser_version, format_id
            ) VALUES (?, ?, ?, '2025-05', 5, 2025, 'test_parser', '1.0', 'fmt_v1')
            """,
            (pg_user, emp_id, sf_id),
        ).lastrowid
        conn.commit()
    finally:
        conn.close()

    res_1 = client.delete(f"/api/users/{pg_user}/salary/records/{r1}")
    assert res_1.status_code == 200
    assert res_1.json() == {"deleted": True, "deleted_files": 0}
    assert pdf_path.exists()

    res_2 = client.delete(f"/api/users/{pg_user}/salary/records/{r2}")
    assert res_2.status_code == 200
    assert res_2.json() == {"deleted": True, "deleted_files": 1}
    assert not pdf_path.exists()


def test_salary_commit_rejects_bad_period_and_duplicate_real_pg(pg_data_dir, pg_user):
    client = TestClient(app, base_url="http://127.0.0.1")
    batch_id = "0123456789abcdef0123456789abcdef"
    staging_dir = pg_data_dir / "users" / "sample-tester" / "_staging" / batch_id
    staging_dir.mkdir(parents=True, exist_ok=True)
    p1 = staging_dir / "slip_a.pdf"
    p1.write_bytes(b"%PDF-1.4 synthetic payslip A")
    p2 = staging_dir / "slip_b.pdf"
    p2.write_bytes(b"%PDF-1.4 synthetic payslip B")

    # 1. Missing / invalid / 1970-01 pay period rejected with 400 and staging preserved
    for bad_period in (None, "", "1970-01", "2025-13"):
        bad_res = client.post(
            f"/api/users/{pg_user}/salary/upload/commit",
            json={
                "batch_id": batch_id,
                "approved_files": [
                    {
                        "filename": "slip_a.pdf",
                        "metadata": {"employer_name": "Sample Corp", "pay_period": bad_period},
                        "earnings": [],
                        "deductions": [],
                    }
                ],
            },
        )
        assert bad_res.status_code == 400
        assert p1.exists()

    # 2. Valid commit succeeds
    ok_res = client.post(
        f"/api/users/{pg_user}/salary/upload/commit",
        json={
            "batch_id": batch_id,
            "approved_files": [
                {
                    "filename": "slip_a.pdf",
                    "metadata": {
                        "employer_name": "Sample Corp",
                        "pay_period": "2025-07",
                        "payslip_month": 7,
                        "payslip_year": 2025,
                    },
                    "total_earnings": 100000,
                    "total_deductions": 10000,
                    "net_salary": 90000,
                    "earnings": [{"original_label": "Basic", "amount": 100000}],
                    "deductions": [{"original_label": "TDS", "amount": 10000}],
                }
            ],
        },
    )
    assert ok_res.status_code == 200
    assert ok_res.json()["results"][0]["pay_period"] == "2025-07"

    # 3. Duplicate (employer, pay_period, payslip_type) from a different file is rejected with 400
    batch_id_2 = "fedcba9876543210fedcba9876543210"
    staging_dir_2 = pg_data_dir / "users" / "sample-tester" / "_staging" / batch_id_2
    staging_dir_2.mkdir(parents=True, exist_ok=True)
    p2_dup = staging_dir_2 / "slip_b.pdf"
    p2_dup.write_bytes(b"%PDF-1.4 synthetic payslip B different bytes")

    dup_res = client.post(
        f"/api/users/{pg_user}/salary/upload/commit",
        json={
            "batch_id": batch_id_2,
            "approved_files": [
                {
                    "filename": "slip_b.pdf",
                    "metadata": {
                        "employer_name": "sample corp",
                        "pay_period": "2025-07",
                        "payslip_month": 7,
                        "payslip_year": 2025,
                    },
                    "total_earnings": 100000,
                    "total_deductions": 10000,
                    "net_salary": 90000,
                    "earnings": [],
                    "deductions": [],
                }
            ],
        },
    )
    assert dup_res.status_code == 400
    assert "duplicate" in dup_res.json()["detail"].lower()
    assert p2_dup.exists()


def test_upload_commit_atomic_rollback_preserves_staging_real_pg(pg_data_dir, pg_user, monkeypatch):
    client = TestClient(app, base_url="http://127.0.0.1")
    batch_id = "11223344556677889900aabbccddeeff"
    staging_dir = pg_data_dir / "users" / "sample-tester" / "_staging" / batch_id
    staging_dir.mkdir(parents=True, exist_ok=True)
    f1 = staging_dir / "bank_ok.csv"
    f1.write_text("Date,Narration,Debit,Credit,Balance\n", encoding="utf-8")
    f2 = staging_dir / "bank_fail.csv"
    f2.write_text("Date,Narration,Debit,Credit,Balance\n", encoding="utf-8")

    dest_dir = pg_data_dir / "users" / "sample-tester" / "Bank"
    before_dest = set(dest_dir.glob("*")) if dest_dir.exists() else set()

    conn = db_mod.get_connection()
    try:
        before_sf = conn.execute("SELECT COUNT(*) AS cnt FROM source_files WHERE user_id = ?", (pg_user,)).fetchone()["cnt"]
        before_bt = conn.execute("SELECT COUNT(*) AS cnt FROM bank_transactions WHERE user_id = ?", (pg_user,)).fetchone()["cnt"]
    finally:
        conn.close()

    real_persist = ui_router.persist_parsed_statement
    call_count = {"n": 0}

    def _fail_on_second(*args, **kwargs):
        call_count["n"] += 1
        if call_count["n"] == 2:
            raise RuntimeError("simulated DB failure on file 2")
        return real_persist(*args, **kwargs)

    monkeypatch.setattr(ui_router, "persist_parsed_statement", _fail_on_second)

    # File 1 succeeds inside Postgres, File 2 raises -> full rollback
    res = client.post(
        f"/api/users/{pg_user}/upload/commit",
        json={
            "batch_id": batch_id,
            "platform": "Bank",
            "approved_files": [
                {
                    "filename": "bank_ok.csv",
                    "statement_type": "bank_statement",
                    "bank_transactions": [
                        {
                            "bank_name": "HDFC",
                            "transaction_date": "2025-08-01",
                            "narration": "VALID ROW",
                            "debit": "0",
                            "credit": "1000.00",
                            "balance": "1000.00",
                            "category": "OTHER",
                        }
                    ],
                },
                {
                    "filename": "bank_fail.csv",
                    "statement_type": "bank_statement",
                    "bank_transactions": [
                        {
                            "bank_name": "HDFC",
                            "transaction_date": "2025-08-02",
                            "narration": "SECOND ROW",
                            "debit": "0",
                            "credit": "500.00",
                            "balance": "1500.00",
                            "category": "OTHER",
                        }
                    ],
                },
            ],
        },
    )
    assert res.status_code == 500
    assert "rolled back" in res.json()["detail"].lower()

    # Both staged files remain intact, zero copied files remain in dest_dir, zero rows committed
    assert f1.exists() and f2.exists()
    after_dest = set(dest_dir.glob("*")) if dest_dir.exists() else set()
    assert after_dest == before_dest

    conn = db_mod.get_connection()
    try:
        after_sf = conn.execute("SELECT COUNT(*) AS cnt FROM source_files WHERE user_id = ?", (pg_user,)).fetchone()["cnt"]
        after_bt = conn.execute("SELECT COUNT(*) AS cnt FROM bank_transactions WHERE user_id = ?", (pg_user,)).fetchone()["cnt"]
    finally:
        conn.close()
    assert after_sf == before_sf
    assert after_bt == before_bt


def test_upload_commit_rejects_invalid_rows_with_422(pg_data_dir, pg_user):
    client = TestClient(app, base_url="http://127.0.0.1")
    batch_id = "abcdef0123456789abcdef0123456789"

    bad_payloads = [
        # Bad ISO date on bank transaction
        {
            "filename": "bank.csv",
            "statement_type": "bank_statement",
            "bank_transactions": [
                {
                    "bank_name": "HDFC",
                    "transaction_date": "NOT-A-DATE",
                    "debit": "0",
                    "credit": "100",
                    "balance": "100",
                }
            ],
        },
        # Non-numeric amount on fund ledger
        {
            "filename": "ledger.csv",
            "statement_type": "groww_fund_ledger",
            "fund_ledger": [
                {
                    "source_platform": "Groww",
                    "transaction_date": "2025-08-01",
                    "debit": "abc",
                    "credit": "0",
                    "balance": "0",
                }
            ],
        },
        # NaN on holding value
        {
            "filename": "holdings.xlsx",
            "statement_type": "groww_stocks_holdings",
            "holdings": [
                {
                    "asset_class": "Equity",
                    "instrument_name": "ACME",
                    "source_platform": "Groww",
                    "quantity": "10",
                    "invested_value": "NaN",
                    "current_value": "1000",
                    "unrealized_pnl": "0",
                }
            ],
        },
        # Missing required instrument_name on transaction
        {
            "filename": "tx.xlsx",
            "statement_type": "groww_stocks_orders",
            "transactions": [
                {
                    "asset_class": "Equity",
                    "transaction_type": "BUY",
                    "quantity": "10",
                    "unit_price": "100",
                    "gross_amount": "1000",
                    "execution_date": "2025-08-01",
                }
            ],
        },
    ]

    for approved_file in bad_payloads:
        res = client.post(
            f"/api/users/{pg_user}/upload/commit",
            json={"batch_id": batch_id, "platform": "Auto", "approved_files": [approved_file]},
        )
        assert res.status_code == 422, f"Expected 422 for {approved_file['filename']}, got {res.status_code}: {res.text}"


def test_holdings_snapshot_replacement_and_older_snapshot_guard_real_pg(pg_data_dir):
    from app.parsers.base import ParsedStatement

    conn = db_mod.get_connection()
    uid = conn.execute(
        "INSERT INTO users (name, slug, email) VALUES (?, ?, ?)",
        ("Snap Tester", "snap-tester", "snap@example.com"),
    ).lastrowid
    conn.commit()
    try:
        # 1. CAMS PDF: May then June -> June replaces May holdings while keeping May tx
        cams_may = ParsedStatement(
            statement_type="cams_pdf_cas",
            holdings=[
                {
                    "source_system": "CAMS_PDF", "asset_class": "Mutual Fund",
                    "instrument_name": "Alpha Fund", "folio_no": "111", "source_platform": "CAMS",
                    "quantity": "10", "invested_value": "1000", "current_value": "1100", "unrealized_pnl": "100",
                    "as_of_date": "2025-05-31",
                }
            ],
            transactions=[
                {
                    "source_system": "CAMS_PDF", "asset_class": "Mutual Fund",
                    "instrument_name": "Alpha Fund", "folio_no": "111", "transaction_type": "BUY",
                    "quantity": "10", "unit_price": "100", "gross_amount": "1000",
                    "execution_date": "2025-05-10", "order_status": "Executed",
                }
            ],
        )
        r1 = ingest_mod.persist_parsed_statement(conn, uid, Path("cams_may.pdf"), "h_cams_may", cams_may, set(), set())
        assert r1["holdings_count"] == 1 and r1["transactions_count"] == 1

        cams_jun = ParsedStatement(
            statement_type="cams_pdf_cas",
            holdings=[
                {
                    "source_system": "CAMS_PDF", "asset_class": "Mutual Fund",
                    "instrument_name": "Alpha Fund", "folio_no": "111", "source_platform": "CAMS",
                    "quantity": "12", "invested_value": "1200", "current_value": "1400", "unrealized_pnl": "200",
                    "as_of_date": "2025-06-30",
                }
            ],
            transactions=[],
        )
        r2 = ingest_mod.persist_parsed_statement(conn, uid, Path("cams_jun.pdf"), "h_cams_jun", cams_jun, set(), set())
        assert r2["holdings_count"] == 1 and not r2["holdings_skipped_older_snapshot"]
        h_rows = conn.execute(
            "SELECT as_of_date, quantity FROM consolidated_holdings WHERE user_id = ? AND source_system = 'CAMS_PDF'",
            (uid,),
        ).fetchall()
        assert len(h_rows) == 1
        assert str(h_rows[0]["as_of_date"])[:10] == "2025-06-30"
        tx_cnt = conn.execute(
            "SELECT COUNT(*) AS cnt FROM consolidated_transactions WHERE user_id = ? AND source_system = 'CAMS_PDF'",
            (uid,),
        ).fetchone()["cnt"]
        assert tx_cnt == 1

        # 2. Older CAMS PDF (April) MUST NOT overwrite June holdings
        cams_apr = ParsedStatement(
            statement_type="cams_pdf_cas",
            holdings=[
                {
                    "source_system": "CAMS_PDF", "asset_class": "Mutual Fund",
                    "instrument_name": "Alpha Fund", "folio_no": "111", "source_platform": "CAMS",
                    "quantity": "8", "invested_value": "800", "current_value": "850", "unrealized_pnl": "50",
                    "as_of_date": "2025-04-30",
                }
            ],
            transactions=[],
        )
        r3 = ingest_mod.persist_parsed_statement(conn, uid, Path("cams_apr.pdf"), "h_cams_apr", cams_apr, set(), set())
        assert r3["holdings_skipped_older_snapshot"] is True
        assert r3["holdings_count"] == 0
        h_rows = conn.execute(
            "SELECT as_of_date FROM consolidated_holdings WHERE user_id = ? AND source_system = 'CAMS_PDF'",
            (uid,),
        ).fetchall()
        assert len(h_rows) == 1 and str(h_rows[0]["as_of_date"])[:10] == "2025-06-30"

        # 3. CDSL CAS preserves distinct months (May & June), replaces duplicate June
        for fh, dt_s, val in (
            ("h_cas_may", "2025-05-31", "1000"),
            ("h_cas_jun_1", "2025-06-30", "1100"),
            ("h_cas_jun_2", "2025-06-30", "1200"),
        ):
            cas_stmt = ParsedStatement(
                statement_type="cdsl_cas",
                holdings=[
                    {
                        "source_system": "CDSL_CAS", "asset_class": "Equity",
                        "instrument_name": "Demo Eq", "isin": "INE000000099", "source_platform": "CDSL",
                        "quantity": "10", "invested_value": "0", "current_value": val, "unrealized_pnl": "0",
                        "as_of_date": dt_s,
                    }
                ],
            )
            ingest_mod.persist_parsed_statement(conn, uid, Path(f"{fh}.pdf"), fh, cas_stmt, set(), set())
        cas_rows = conn.execute(
            "SELECT as_of_date, current_value FROM consolidated_holdings WHERE user_id = ? AND source_system = 'CDSL_CAS' ORDER BY as_of_date",
            (uid,),
        ).fetchall()
        assert [(str(r["as_of_date"])[:10], float(r["current_value"])) for r in cas_rows] == [
            ("2025-05-31", 1000.0),
            ("2025-06-30", 1200.0),
        ]

        # 4. US lot replace_account=True removes fully sold omitted symbol; older snapshot refused
        us_jun = ParsedStatement(
            statement_type="us_rsu_lots",
            period_end="2025-06-30",
            us_lots=[
                {
                    "source_system": "US_RSU", "broker_platform": "Fidelity", "asset_class": "Equity",
                    "symbol": "OLDCO", "instrument_name": "Old Co", "share_source": "RS",
                    "acquired_date": "2024-01-10", "quantity": "5", "cost_per_share": "100",
                    "cost_basis": "500", "current_price": "120", "market_value": "600",
                    "gain_loss": "100", "holding_period": "Long Term",
                },
                {
                    "source_system": "US_RSU", "broker_platform": "Fidelity", "asset_class": "Equity",
                    "symbol": "NEWCO", "instrument_name": "New Co", "share_source": "RS",
                    "acquired_date": "2024-02-10", "quantity": "3", "cost_per_share": "100",
                    "cost_basis": "300", "current_price": "150", "market_value": "450",
                    "gain_loss": "150", "holding_period": "Long Term",
                },
            ],
        )
        ingest_mod.persist_parsed_statement(conn, uid, Path("us_jun.csv"), "h_us_jun", us_jun, set(), set())

        us_jul = ParsedStatement(
            statement_type="us_rsu_lots",
            period_end="2025-07-31",
            us_lots=[
                {
                    "source_system": "US_RSU", "broker_platform": "Fidelity", "asset_class": "Equity",
                    "symbol": "NEWCO", "instrument_name": "New Co", "share_source": "RS",
                    "acquired_date": "2024-02-10", "quantity": "3", "cost_per_share": "100",
                    "cost_basis": "300", "current_price": "160", "market_value": "480",
                    "gain_loss": "180", "holding_period": "Long Term",
                },
            ],
        )
        ingest_mod.persist_parsed_statement(
            conn, uid, Path("us_jul.csv"), "h_us_jul", us_jul, set(), set(), replace_account=True
        )
        syms = [r["symbol"] for r in conn.execute("SELECT symbol FROM us_stock_lots WHERE user_id = ?", (uid,)).fetchall()]
        assert syms == ["NEWCO"]

        # Older May US snapshot MUST NOT overwrite July NEWCO
        us_may = ParsedStatement(
            statement_type="us_rsu_lots",
            period_end="2025-05-31",
            us_lots=[
                {
                    "source_system": "US_RSU", "broker_platform": "Fidelity", "asset_class": "Equity",
                    "symbol": "OLDCO", "instrument_name": "Old Co", "share_source": "RS",
                    "acquired_date": "2024-01-10", "quantity": "5", "cost_per_share": "100",
                    "cost_basis": "500", "current_price": "110", "market_value": "550",
                    "gain_loss": "50", "holding_period": "Long Term",
                },
            ],
        )
        r_old_us = ingest_mod.persist_parsed_statement(conn, uid, Path("us_may.csv"), "h_us_may", us_may, set(), set())
        assert r_old_us["holdings_skipped_older_snapshot"] is True
        syms_after = [r["symbol"] for r in conn.execute("SELECT symbol FROM us_stock_lots WHERE user_id = ?", (uid,)).fetchall()]
        assert syms_after == ["NEWCO"]
    finally:
        conn.execute("DELETE FROM users WHERE id = ?", (uid,))
        conn.commit()
        conn.close()


def test_row_fingerprint_unique_dedup_across_overlapping_statements_real_pg(pg_data_dir):
    from app.parsers.base import ParsedStatement

    conn = db_mod.get_connection()
    uid = conn.execute(
        "INSERT INTO users (name, slug, email) VALUES (?, ?, ?)",
        ("FP Tester", "fp-tester", "fp@example.com"),
    ).lastrowid
    conn.commit()
    try:
        # Verify 0002_row_fingerprint.sql was applied
        mig = conn.execute(
            "SELECT version FROM schema_migrations WHERE version = '0002_row_fingerprint.sql'"
        ).fetchone()
        assert mig is not None

        # Two legitimate identical same-day Zerodha orders (no external_order_id) + 1 bank row
        tx_same = {
            "source_system": "Zerodha", "asset_class": "Equity", "instrument_name": "SAMPLE CO",
            "isin": "INE000000077", "symbol": "SMP", "transaction_type": "BUY",
            "quantity": "10", "unit_price": "100.00", "gross_amount": "1000.00",
            "execution_date": "2025-07-01", "order_status": "Executed", "market": "IN", "currency": "INR",
        }
        bank_row = {
            "bank_name": "HDFC Bank", "transaction_date": "2025-07-01",
            "narration": "UPI DEPOSIT", "reference_no": "UTR123",
            "debit": "1000.00", "credit": "0.00", "balance": "9000.00",
            "category": "OTHER", "matched_platform": None,
        }
        s1 = ParsedStatement(
            statement_type="zerodha_tradebook",
            transactions=[dict(tx_same), dict(tx_same)],
            bank_transactions=[dict(bank_row)],
        )
        r1 = ingest_mod.persist_parsed_statement(conn, uid, Path("z1.csv"), "h_fp_1", s1, set(), set())
        assert r1["transactions_count"] == 2
        assert r1["bank_tx_count"] == 1

        # Overlapping second file with same 2 identical trades + 1 new trade + same bank row + 1 new bank row
        tx_new = dict(tx_same, execution_date="2025-07-02")
        bank_new = dict(bank_row, transaction_date="2025-07-02", reference_no="UTR124", balance="8000.00")
        s2 = ParsedStatement(
            statement_type="zerodha_tradebook",
            transactions=[dict(tx_same), dict(tx_same), tx_new],
            bank_transactions=[dict(bank_row), bank_new],
        )
        r2 = ingest_mod.persist_parsed_statement(conn, uid, Path("z2.csv"), "h_fp_2", s2, set(), set())
        assert r2["transactions_count"] == 1
        assert r2["bank_tx_count"] == 1

        tx_cnt = conn.execute("SELECT COUNT(*) AS cnt FROM consolidated_transactions WHERE user_id = ?", (uid,)).fetchone()["cnt"]
        bt_cnt = conn.execute("SELECT COUNT(*) AS cnt FROM bank_transactions WHERE user_id = ?", (uid,)).fetchone()["cnt"]
        assert tx_cnt == 3
        assert bt_cnt == 2

        # Direct duplicate insert with same (user_id, row_fingerprint) is rejected by PostgreSQL UNIQUE index
        fp_val = conn.execute(
            "SELECT row_fingerprint FROM bank_transactions WHERE user_id = ? LIMIT 1",
            (uid,),
        ).fetchone()["row_fingerprint"]
        assert fp_val is not None
        with pytest.raises(Exception):
            conn.execute(
                """
                INSERT INTO bank_transactions (
                    user_id, source_file_id, bank_name, transaction_date, narration,
                    debit, credit, balance, category, row_fingerprint
                ) VALUES (?, (SELECT id FROM source_files WHERE user_id = ? LIMIT 1),
                          'HDFC Bank', '2025-07-01', 'DUP', 0, 0, 0, 'OTHER', ?)
                """,
                (uid, uid, fp_val),
            )
        conn.rollback()
    finally:
        conn.execute("DELETE FROM users WHERE id = ?", (uid,))
        conn.commit()
        conn.close()


def test_dividends_and_tax_simulation_real_pg(pg_data_dir, pg_user):
    client = TestClient(app, base_url="http://127.0.0.1")
    old_acq = date.today() - timedelta(days=900)
    buy_dt = date.today() - timedelta(days=500)

    conn = db_mod.get_connection()
    try:
        sf_id = conn.execute(
            """
            INSERT INTO source_files (user_id, filename, file_path, statement_type, file_hash, rows_parsed)
            VALUES (?, 'mix.csv', '/tmp/mix.csv', 'us_dividend_pdf', 'hash_mix_1', 5)
            """,
            (pg_user,),
        ).lastrowid
        # US dividend + withholding + refund
        conn.execute(
            """
            INSERT INTO consolidated_transactions (
                user_id, source_file_id, source_system, asset_class, instrument_name, symbol,
                transaction_type, quantity, unit_price, gross_amount, execution_date, market, currency
            ) VALUES (?, ?, 'US_Fidelity', 'Equity', 'ACME', 'ACME', 'DIVIDEND', 1, 100, 100.00, '2025-06-15', 'US', 'USD')
            """,
            (pg_user, sf_id),
        )
        conn.execute(
            """
            INSERT INTO consolidated_transactions (
                user_id, source_file_id, source_system, asset_class, instrument_name, symbol,
                transaction_type, quantity, unit_price, gross_amount, execution_date, market, currency
            ) VALUES (?, ?, 'US_Fidelity', 'Equity', 'ACME', 'ACME', 'TAX_WITHHOLDING', 1, 25, 25.00, '2025-06-15', 'US', 'USD')
            """,
            (pg_user, sf_id),
        )
        conn.execute(
            """
            INSERT INTO consolidated_transactions (
                user_id, source_file_id, source_system, asset_class, instrument_name, symbol,
                transaction_type, quantity, unit_price, gross_amount, execution_date, market, currency
            ) VALUES (?, ?, 'US_Fidelity', 'Equity', 'ACME', 'ACME', 'TAX_WITHHOLDING', 1, 5, -5.00, '2025-06-20', 'US', 'USD')
            """,
            (pg_user, sf_id),
        )
        # Indian holding + matching BUY tx for holding-horizon LT P&L = 225,000
        conn.execute(
            """
            INSERT INTO consolidated_holdings (
                user_id, source_file_id, source_system, asset_class, instrument_name, isin,
                source_platform, quantity, avg_buy_price, invested_value, current_price, current_value, unrealized_pnl
            ) VALUES (?, ?, 'Zerodha', 'Equity', 'SAMPLE IN', 'INE000000001', 'Zerodha', 100, 1000, 100000, 3250, 325000, 225000)
            """,
            (pg_user, sf_id),
        )
        conn.execute(
            """
            INSERT INTO consolidated_transactions (
                user_id, source_file_id, source_system, asset_class, instrument_name, isin,
                transaction_type, quantity, unit_price, gross_amount, execution_date, market, currency
            ) VALUES (?, ?, 'Zerodha', 'Equity', 'SAMPLE IN', 'INE000000001', 'BUY', 100, 1000, 100000, ?, 'IN', 'INR')
            """,
            (pg_user, sf_id, buy_dt.isoformat()),
        )
        # US LT stock lot (gain in USD = 1000)
        conn.execute(
            """
            INSERT INTO us_stock_lots (
                user_id, source_file_id, source_system, broker_platform, asset_class, symbol,
                instrument_name, acquired_date, quantity, cost_per_share, cost_basis,
                current_price, market_value, gain_loss, holding_period, currency
            ) VALUES (?, ?, 'US_RSU', 'Fidelity', 'Equity', 'ACME', 'ACME Inc', ?, 10, 100, 1000, 200, 2000, 1000, 'Long Term', 'USD')
            """,
            (pg_user, sf_id, old_acq.isoformat()),
        )
        conn.commit()
    finally:
        conn.close()

    conn = db_mod.get_connection()
    try:
        def _rate_on(dt_s: str) -> float:
            row = conn.execute(
                """
                SELECT tt_buy FROM fx_rates
                WHERE currency = 'USD' AND rate_date <= ?
                ORDER BY rate_date DESC
                LIMIT 1
                """,
                (dt_s,),
            ).fetchone()
            assert row is not None
            return round(float(row["tt_buy"]), 4)

        expected_fx_div = _rate_on("2025-06-15")
        expected_fx_ref = _rate_on("2025-06-20")
    finally:
        conn.close()

    div_res = client.get(f"/api/analytics/dividends?user_id={pg_user}")
    assert div_res.status_code == 200
    div_data = div_res.json()
    assert div_data["summary"]["us_gross_usd"] == 100.0
    assert div_data["summary"]["us_withholding_tax_usd"] == 20.0
    assert div_data["summary"]["us_net_usd"] == 80.0
    div_ev = next(e for e in div_data["events"] if e["execution_date"] == "2025-06-15" and e["transaction_type"] == "DIVIDEND")
    ref_ev = next(e for e in div_data["events"] if e["execution_date"] == "2025-06-20" and e["transaction_type"] == "TAX_WITHHOLDING")
    # Matches exact historical SBI TT Buy rates stored in Postgres
    assert div_ev["fx_rate"] == expected_fx_div
    assert ref_ev["fx_rate"] == expected_fx_ref
    assert ref_ev["amount_native"] == -5.0

    tax_res = client.get(f"/api/intelligence/tax-simulation?user_id={pg_user}")
    assert tax_res.status_code == 200
    tax_summary = tax_res.json()["summary"]
    assert tax_summary["india_lt_unrealized_gain_inr"] == 225000.0
    # (225,000 - 125,000) * 0.125 = 12,500
    assert tax_summary["estimated_tax_on_india_gains_inr"] == 12500.0
    # US LT gain taxed at 12.5% with NO 1.25L exemption
    assert tax_summary["us_lt_unrealized_gain_inr"] > 0
    assert tax_summary["estimated_tax_on_us_gains_inr"] == pytest.approx(
        round(tax_summary["us_lt_unrealized_gain_inr"] * 0.125, 2), abs=0.05
    )


def test_epf_preview_commit_keeps_raw_ids_and_eligibility_dedup_real_pg(pg_data_dir, pg_user):
    """Upload preview returns masked EPF IDs; commit must restore raw IDs from staged file so
    transfer matching and eligibility double-count protection work on real PostgreSQL."""
    client = TestClient(app, base_url="http://127.0.0.1")
    old_mid = "APHYD00000000000000101"
    new_mid = "APHYD00000000000000202"
    raw_uan = "100000009999"

    # Old employer passbook intentionally omits TRANSFER_OUT; new passbook has TRANSFER_IN referencing raw old_mid
    epf_csv = (
        "UAN,Member ID,Company,FY,Wage Month,Date,Particulars,EE_Deposit,ER_Deposit,Pension,EE Withdrawal,ER Withdrawal\n"
        f"{raw_uan},{old_mid},Synth Corp A,FY 2023-24,Apr-2023,15/05/2023,Cont. For Due-Month 052023,15000,15000,1250,0,0\n"
        f"{raw_uan},{new_mid},Synth Corp B,FY 2024-25,May-2024,15/06/2024,TRANSFER IN (Old Member Id- :{old_mid} ),15000,15000,0,0,0\n"
        f"{raw_uan},{new_mid},Synth Corp B,FY 2024-25,Jun-2024,15/07/2024,Cont. For Due-Month 072024,5000,5000,1250,0,0\n"
    )

    prev = client.post(
        f"/api/users/{pg_user}/upload/preview",
        data={"platform": "EPF"},
        files=[("files", ("epf_passbook.csv", epf_csv.encode("utf-8"), "text/csv"))],
    )
    assert prev.status_code == 200, prev.text
    p_data = prev.json()
    batch_id = p_data["batch_id"]
    p_file = p_data["files"][0]
    assert p_file["statement_type"] == "epf_passbook"
    assert len(p_file["epf_entries"]) == 3

    # Preview MUST mask member_id, uan, and embedded particulars IDs
    assert p_file["epf_entries"][0]["member_id"] == "XXXXXXXXXXXXXXXXXX0101"
    assert p_file["epf_entries"][0]["uan"] == "XXXXXXXX9999"
    assert p_file["epf_entries"][1]["member_id"] == "XXXXXXXXXXXXXXXXXX0202"
    assert old_mid not in p_file["epf_entries"][1]["particulars"]
    assert "XXXXXXXXXXXXXXXXXX0101" in p_file["epf_entries"][1]["particulars"]

    # Echo masked preview rows back to commit (with a non-PII edit to verify edits survive)
    edited_entries = [dict(e) for e in p_file["epf_entries"]]
    edited_entries[0]["company_name"] = "Synth Corp A Edited"

    commit_res = client.post(
        f"/api/users/{pg_user}/upload/commit",
        json={
            "batch_id": batch_id,
            "platform": "EPF",
            "approved_files": [
                {
                    "filename": p_file["filename"],
                    "statement_type": p_file["statement_type"],
                    "period_start": p_file.get("period_start"),
                    "period_end": p_file.get("period_end"),
                    "epf_entries": edited_entries,
                }
            ],
        },
    )
    assert commit_res.status_code == 200, commit_res.text
    assert commit_res.json()["imported_files"] == 1

    # Verify raw unmasked IDs were persisted in Postgres while user edit was kept
    conn = db_mod.get_connection()
    try:
        db_rows = conn.execute(
            "SELECT member_id, uan, company_name FROM epf_passbook_entries WHERE user_id = ? ORDER BY transaction_date ASC, id ASC",
            (pg_user,),
        ).fetchall()
        assert len(db_rows) == 3
        assert db_rows[0]["member_id"] == old_mid
        assert db_rows[0]["uan"] == raw_uan
        assert db_rows[0]["company_name"] == "Synth Corp A Edited"
        assert db_rows[1]["member_id"] == new_mid
        assert db_rows[1]["uan"] == raw_uan
    finally:
        conn.close()

    # Summary endpoint masks identifiers
    sum_res = client.get(f"/api/epf/summary?user_id={pg_user}")
    assert sum_res.status_code == 200
    s_data = sum_res.json()
    assert all(c["member_id"].startswith("XXXX") for c in s_data["by_company"])
    assert all(c["uan"] == "XXXXXXXX9999" for c in s_data["by_company"])
    assert all(e["member_id"].startswith("XXXX") for e in s_data["entries"])
    assert all(e["uan"] == "XXXXXXXX9999" for e in s_data["entries"])
    assert s_data["transfer_audit"]["transfers"][0]["from_member_id"] == "XXXXXXXXXXXXXXXXXX0101"
    assert s_data["transfer_audit"]["transfers"][0]["to_member_id"] == "XXXXXXXXXXXXXXXXXX0202"

    # Eligibility MUST match raw old_mid and NOT double-count (30k transfer-in + 10k new contrib = 40k, NOT 70k)
    elig_get = client.get(f"/api/epf/eligibility?user_id={pg_user}&calculation_date=2026-12-01")
    assert elig_get.status_code == 200
    e_data = elig_get.json()
    assert e_data["balances"]["total_epf_balance"] == 40000.0
    tl = e_data["service_summary"]["timeline"]
    assert tl[0]["member_id"] == "XXXXXXXXXXXXXXXXXX0101"
    assert tl[0]["transferred_to_member_id"] == "XXXXXXXXXXXXXXXXXX0202"
    assert tl[1]["member_id"] == "XXXXXXXXXXXXXXXXXX0202"
    assert old_mid not in str(e_data["missing_information"])
    assert new_mid not in str(e_data["missing_information"])

    elig_post = client.post(
        "/api/epf/eligibility",
        json={"user_id": pg_user, "calculation_date": "2026-12-01"},
    )
    assert elig_post.status_code == 200
    assert elig_post.json()["balances"]["total_epf_balance"] == 40000.0


def test_epf_repair_masked_ids_dry_run_and_apply_real_pg(pg_data_dir, pg_user, tmp_path, capsys):
    """CLI repairs legacy masked EPF rows from verified original files, skips missing/tampered
    files, defaults to dry-run, preserves non-ID edits, and never prints PII."""
    from app.epf.repair_masked_ids import repair_masked_epf_rows
    from app.privacy import mask_identifier

    old_mid = "APHYD00000000000000303"
    new_mid = "APHYD00000000000000404"
    raw_uan = "100000007777"
    masked_old = mask_identifier(old_mid)
    masked_new = mask_identifier(new_mid)
    masked_uan = mask_identifier(raw_uan)

    valid_csv = tmp_path / "epf_legacy.csv"
    valid_csv.write_text(
        "UAN,Member ID,Company,FY,Wage Month,Date,Particulars,EE_Deposit,ER_Deposit,Pension,EE Withdrawal,ER Withdrawal\n"
        f"{raw_uan},{old_mid},Legacy Corp A,FY 2023-24,Apr-2023,15/05/2023,Cont. For Due-Month 052023,15000,15000,1250,0,0\n"
        f"{raw_uan},{new_mid},Legacy Corp B,FY 2024-25,May-2024,15/06/2024,TRANSFER IN (Old Member Id- :{old_mid} ),15000,15000,0,0,0\n"
        f"{raw_uan},{new_mid},Legacy Corp B,FY 2024-25,Jun-2024,15/07/2024,Cont. For Due-Month 072024,5000,5000,1250,0,0\n",
        encoding="utf-8",
    )
    valid_hash = ingest_mod._sha256(valid_csv)

    tampered_csv = tmp_path / "epf_tampered.csv"
    tampered_csv.write_text(valid_csv.read_text(encoding="utf-8"), encoding="utf-8")

    conn = db_mod.get_connection()
    uid = conn.execute(
        "INSERT INTO users (name, slug, email) VALUES (?, ?, ?)",
        ("EPF Repair Tester", "epf-repair-tester", "epf-repair@example.com"),
    ).lastrowid
    try:
        sf_valid = conn.execute(
            "INSERT INTO source_files (user_id, filename, file_path, statement_type, file_hash, rows_parsed) VALUES (?, ?, ?, ?, ?, ?)",
            (uid, valid_csv.name, str(valid_csv), "epf_passbook", valid_hash, 3),
        ).lastrowid
        sf_missing = conn.execute(
            "INSERT INTO source_files (user_id, filename, file_path, statement_type, file_hash, rows_parsed) VALUES (?, ?, ?, ?, ?, ?)",
            (uid, "gone.csv", str(tmp_path / "gone.csv"), "epf_passbook", "deadbeef" * 8, 1),
        ).lastrowid
        sf_tampered = conn.execute(
            "INSERT INTO source_files (user_id, filename, file_path, statement_type, file_hash, rows_parsed) VALUES (?, ?, ?, ?, ?, ?)",
            (uid, tampered_csv.name, str(tampered_csv), "epf_passbook", "0" * 64, 1),
        ).lastrowid

        # Legacy masked rows for valid file (with an edited company_name on row 1)
        conn.executemany(
            """
            INSERT INTO epf_passbook_entries (
                user_id, source_file_id, uan, member_id, company_name, financial_year,
                wage_month, transaction_date, particulars, tx_type,
                ee_deposit, er_deposit, eps_contribution, ee_withdrawal, er_withdrawal
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            [
                (uid, sf_valid, masked_uan, masked_old, "Legacy Corp A Edited", "FY 2023-24", "Apr-2023", "2023-05-15", "Cont. For Due-Month 052023", "CONTRIBUTION", "15000.00", "15000.00", "1250.00", "0.00", "0.00"),
                (uid, sf_valid, masked_uan, masked_new, "Legacy Corp B", "FY 2024-25", "May-2024", "2024-06-15", f"TRANSFER IN (Old Member Id- :{old_mid} )", "TRANSFER_IN", "15000.00", "15000.00", "0.00", "0.00", "0.00"),
                (uid, sf_valid, masked_uan, masked_new, "Legacy Corp B", "FY 2024-25", "Jun-2024", "2024-07-15", "Cont. For Due-Month 072024", "CONTRIBUTION", "5000.00", "5000.00", "1250.00", "0.00", "0.00"),
                (uid, sf_missing, masked_uan, masked_old, "Missing Corp", "FY 2023-24", "Apr-2023", "2023-05-15", "Cont", "CONTRIBUTION", "100.00", "100.00", "0.00", "0.00", "0.00"),
                (uid, sf_tampered, masked_uan, masked_old, "Tampered Corp", "FY 2023-24", "Apr-2023", "2023-05-15", "Cont", "CONTRIBUTION", "200.00", "200.00", "0.00", "0.00", "0.00"),
            ],
        )
        conn.commit()

        # 1. Dry-run: reports planned fixes, leaves DB untouched
        dry = repair_masked_epf_rows(conn, user_id=uid, apply=False)
        assert dry["mode"] == "dry_run"
        assert dry["rows_with_masked_ids"] == 5
        assert dry["rows_repaired"] == 3
        assert dry["member_id_repaired"] == 3
        assert dry["uan_repaired"] == 3
        assert dry["rows_unresolved"] == 2
        statuses = {f["source_file_id"]: f["status"] for f in dry["files"]}
        assert statuses[sf_valid] == "would_repair"
        assert statuses[sf_missing] == "missing_file"
        assert statuses[sf_tampered] == "hash_mismatch"

        still_masked = conn.execute(
            "SELECT member_id FROM epf_passbook_entries WHERE source_file_id = ? ORDER BY id ASC",
            (sf_valid,),
        ).fetchall()
        assert still_masked[0]["member_id"] == masked_old

        # 2. CLI main() dry-run prints zero PII
        from app.epf.repair_masked_ids import main as repair_main

        assert repair_main(["--user-id", str(uid)]) == 0
        out = capsys.readouterr().out
        for secret in (old_mid, new_mid, raw_uan, masked_old, masked_new, masked_uan, "Legacy Corp"):
            assert secret not in out
        assert "Dry-run only" in out

        # 3. Apply: repairs valid file, preserves edited company_name, skips missing/tampered
        applied = repair_masked_epf_rows(conn, user_id=uid, apply=True)
        assert applied["mode"] == "apply"
        assert applied["rows_repaired"] == 3
        assert applied["rows_unresolved"] == 2

        fixed_rows = conn.execute(
            "SELECT member_id, uan, company_name FROM epf_passbook_entries WHERE source_file_id = ? ORDER BY id ASC",
            (sf_valid,),
        ).fetchall()
        assert fixed_rows[0]["member_id"] == old_mid
        assert fixed_rows[0]["uan"] == raw_uan
        assert fixed_rows[0]["company_name"] == "Legacy Corp A Edited"
        assert fixed_rows[1]["member_id"] == new_mid
        assert fixed_rows[2]["member_id"] == new_mid

        untouched = conn.execute(
            "SELECT member_id FROM epf_passbook_entries WHERE source_file_id IN (?, ?)",
            (sf_missing, sf_tampered),
        ).fetchall()
        assert all(r["member_id"] == masked_old for r in untouched)

        # 4. Eligibility now deduplicates transfer balance cleanly (valid 40k + missing 0.2k + tampered 0.4k)
        # Verify valid file's transfer pair alone via separate check: idempotent second run finds 0 repairs
        second = repair_masked_epf_rows(conn, user_id=uid, apply=False)
        assert second["rows_with_masked_ids"] == 2
        assert second["rows_repaired"] == 0
        assert second["rows_unresolved"] == 2
    finally:
        conn.execute("DELETE FROM users WHERE id = ?", (uid,))
        conn.commit()
        conn.close()


def test_balance_sheet_account_masking_reveal_and_epf_particulars_masking_real_pg(pg_data_dir, pg_user):
    client = TestClient(app, base_url="http://127.0.0.1")
    raw_acct = "HDFCFD9988776655"
    masked_acct = "XXXXXXXXXXXX6655"

    # 1. Create returns masked account_or_policy_no
    c_res = client.post(
        f"/api/balance-sheet/items?user_id={pg_user}",
        json={
            "sub_type": "BANK_FD",
            "name": "Synth FD",
            "institution": "Synth Bank",
            "account_or_policy_no": raw_acct,
            "current_value": 100000,
        },
    )
    assert c_res.status_code == 200, c_res.text
    item_id = c_res.json()["item"]["id"]
    assert c_res.json()["item"]["account_or_policy_no"] == masked_acct
    assert c_res.json()["item"]["has_account_or_policy_no"] is True

    # 2. List and Summary mask account_or_policy_no
    l_res = client.get(f"/api/balance-sheet/items?user_id={pg_user}")
    assert l_res.status_code == 200
    assert raw_acct not in str(l_res.json())
    assert any(it["id"] == item_id and it["account_or_policy_no"] == masked_acct for it in l_res.json()["items"])

    s_res = client.get(f"/api/balance-sheet/summary?user_id={pg_user}")
    assert s_res.status_code == 200
    assert raw_acct not in str(s_res.json())

    # 3. PATCH echoing masked account_or_policy_no must NOT overwrite raw DB value
    p_res = client.patch(
        f"/api/balance-sheet/items/{item_id}?user_id={pg_user}",
        json={"name": "Synth FD Updated", "account_or_policy_no": masked_acct},
    )
    assert p_res.status_code == 200
    assert p_res.json()["item"]["name"] == "Synth FD Updated"
    assert p_res.json()["item"]["account_or_policy_no"] == masked_acct

    # 4. Explicit reveal returns raw value with Cache-Control: no-store and enforces user_id scoping
    r_res = client.post(f"/api/balance-sheet/items/{item_id}/reveal?user_id={pg_user}")
    assert r_res.status_code == 200
    assert r_res.headers.get("cache-control") == "no-store"
    assert r_res.json() == {"id": item_id, "account_or_policy_no": raw_acct}

    r_other = client.post(f"/api/balance-sheet/items/{item_id}/reveal?user_id={pg_user + 999}")
    assert r_other.status_code == 404

    # 5. EPF summary masks Old Member Id embedded in free-text particulars (self-contained row)
    conn = db_mod.get_connection()
    uid_epf = conn.execute(
        "INSERT INTO users (name, slug, email) VALUES (?, ?, ?)",
        ("EPF Part Tester", "epf-part-tester", "epf-part@example.com"),
    ).lastrowid
    try:
        old_mid = "APHYD00000000000000101"
        new_mid = "APHYD00000000000000202"
        sf_id = conn.execute(
            "INSERT INTO source_files (user_id, filename, file_path, statement_type, file_hash, rows_parsed) VALUES (?, ?, ?, ?, ?, ?)",
            (uid_epf, "p.csv", "p.csv", "epf_passbook", "f" * 64, 1),
        ).lastrowid
        conn.execute(
            """
            INSERT INTO epf_passbook_entries (
                user_id, source_file_id, uan, member_id, company_name, financial_year,
                wage_month, transaction_date, particulars, tx_type,
                ee_deposit, er_deposit, eps_contribution, ee_withdrawal, er_withdrawal
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                uid_epf, sf_id, "100000009999", new_mid, "Synth Corp B", "FY 2024-25",
                "May-2024", "2024-06-15", f"TRANSFER IN (Old Member Id- :{old_mid} )", "TRANSFER_IN",
                "15000.00", "15000.00", "0.00", "0.00", "0.00",
            ),
        )
        conn.commit()

        epf_sum = client.get(f"/api/epf/summary?user_id={uid_epf}")
        assert epf_sum.status_code == 200
        tr_entries = [e for e in epf_sum.json()["entries"] if e["tx_type"] == "TRANSFER_IN"]
        assert len(tr_entries) == 1
        assert old_mid not in tr_entries[0]["particulars"]
        assert "XXXXXXXXXXXXXXXXXX0101" in tr_entries[0]["particulars"]
    finally:
        conn.execute("DELETE FROM users WHERE id = ?", (uid_epf,))
        conn.commit()
        conn.close()

    # Cleanup balance sheet item
    assert client.delete(f"/api/balance-sheet/items/{item_id}?user_id={pg_user}").status_code == 200
