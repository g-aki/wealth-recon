"""Phase 1 unit tests: migration runner, canonical instrument keys, user_ids resolution, and API contracts."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app import db as db_mod
from app.db import SCHEMA_PATH, apply_migrations  # noqa: E402
from app.foundation import _make_canonical_key, resolve_user_ids  # noqa: E402


class _FakeMigrationRawCursor:
    def __init__(self, applied: set):
        self.applied = applied

    def execute(self, sql: str, params=None):
        if "INSERT INTO schema_migrations" in sql and params:
            self.applied.add(params[0])


class _FakeMigrationRawConn:
    def __init__(self, applied: set):
        self.applied = applied

    def cursor(self):
        return _FakeMigrationRawCursor(self.applied)


class _FakeMigrationCursor:
    def __init__(self, rows):
        self._rows = rows

    def fetchall(self):
        return self._rows


class _FakeMigrationConn:
    def __init__(self, applied=None, users=None):
        self.applied = set(applied or [])
        self._conn = _FakeMigrationRawConn(self.applied)
        self.executed_scripts = []
        self.users = users or [{"id": 1}, {"id": 3}]

    def executescript(self, script: str):
        self.executed_scripts.append(script)

    def execute(self, sql: str, params=None):
        if "FROM schema_migrations" in sql:
            return _FakeMigrationCursor([{"version": v} for v in sorted(self.applied)])
        if "SELECT id FROM users" in sql:
            return _FakeMigrationCursor(self.users)
        return _FakeMigrationCursor([])


def test_schema_contains_all_tables_and_apply_migrations_is_idempotent(tmp_path, monkeypatch):
    assert SCHEMA_PATH.exists()
    schema_sql = SCHEMA_PATH.read_text(encoding="utf-8")
    for tbl in (
        "users",
        "source_files",
        "consolidated_holdings",
        "consolidated_transactions",
        "us_stock_lots",
        "fx_rates",
        "bank_transactions",
        "epf_passbook_entries",
        "instrument_master",
        "corporate_actions",
        "balance_sheet_items",
        "financial_goals",
        "salary_employers",
        "salary_records",
        "salary_components",
        "salary_component_mappings",
    ):
        assert f"CREATE TABLE IF NOT EXISTS {tbl}" in schema_sql

    # Verify apply_migrations runs pending .sql files once and skips on repeat
    mig_dir = tmp_path / "migrations"
    mig_dir.mkdir()
    (mig_dir / "001_sample.sql").write_text("SELECT 1;", encoding="utf-8")
    monkeypatch.setattr(db_mod, "MIGRATIONS_DIR", mig_dir)

    conn = _FakeMigrationConn()
    first = apply_migrations(conn)  # type: ignore[arg-type]
    assert first == ["001_sample.sql"]

    # Second run skips already applied migrations
    second = apply_migrations(conn)  # type: ignore[arg-type]
    assert second == []


def test_make_canonical_key_priority():
    assert _make_canonical_key("ine002a01018", "RELIANCE", "Reliance Industries", "IN") == "ISIN:INE002A01018"
    assert _make_canonical_key(None, "avgo", "Broadcom Inc.", "US") == "US:SYM:AVGO"
    assert _make_canonical_key(None, None, "HDFC Nifty 50 Index", "IN") == "IN:NAME:HDFC_NIFTY_50_INDEX"


def test_resolve_user_ids():
    conn = _FakeMigrationConn(users=[{"id": 1}, {"id": 3}])
    assert resolve_user_ids(conn, user_id=1, user_ids=None) == [1]
    assert resolve_user_ids(conn, user_id=1, user_ids="all") == [1, 3]
    assert resolve_user_ids(conn, user_id=1, user_ids="3, 1, 3") == [3, 1]

    with pytest.raises(ValueError):
        resolve_user_ids(conn, user_id=1, user_ids="1,abc")
