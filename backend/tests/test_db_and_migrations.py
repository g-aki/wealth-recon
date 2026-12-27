"""Phase 6 tests: SQL placeholder translation, RETURNING guard, and baseline migration runner."""

from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.db import MIGRATIONS_DIR, PgConnection, _translate_placeholders, apply_migrations  # noqa: E402


class _FakeRawCursor:
    def __init__(self):
        self.executed = []
        self.description = [("id",)]
        self.rowcount = 1

    def execute(self, sql, params=None):
        self.executed.append((sql, params))

    def fetchone(self):
        return {"id": 7}


class _FakeRawConn:
    def __init__(self):
        self.closed = False
        self.cur = _FakeRawCursor()

    def cursor(self, cursor_factory=None):
        return self.cur

    def rollback(self):
        return None

    def close(self):
        self.closed = True


def test_translate_placeholders_preserves_literals_and_comments():
    sql = (
        "SELECT * FROM bank_transactions "
        "WHERE narration = 'why?''not' AND remarks = \"col?\" "
        "-- trailing ? comment\n"
        "AND user_id = ? /* block ? comment */ AND amount > ?"
    )
    translated = _translate_placeholders(sql)
    assert "'why?''not'" in translated
    assert '"col?"' in translated
    assert "-- trailing ? comment" in translated
    assert "/* block ? comment */" in translated
    assert "AND user_id = %s" in translated
    assert "AND amount > %s" in translated


def test_pg_connection_respects_lowercase_returning_and_on_conflict():
    raw = _FakeRawConn()
    with PgConnection(raw) as conn:
        conn.execute("INSERT INTO users (name) VALUES (?) returning id", ("Alice",))
        assert raw.cur.executed[0][0].endswith("returning id")
        assert raw.cur.executed[0][0].count("RETURNING") == 0

        conn.execute("INSERT INTO users (name) VALUES (?) on conflict do nothing", ("Bob",))
        assert "RETURNING id" not in raw.cur.executed[1][0]


def test_baseline_migration_directory_and_idempotency():
    assert MIGRATIONS_DIR.exists()
    assert (MIGRATIONS_DIR / "0001_baseline_schema.sql").exists()

    applied = set()

    class _MigRawCursor:
        def execute(self, sql, params=None):
            if "INSERT INTO schema_migrations" in sql and params:
                applied.add(params[0])

    class _MigRawConn:
        def cursor(self):
            return _MigRawCursor()

    class _MigCursor:
        def __init__(self, rows):
            self._rows = rows

        def fetchall(self):
            return self._rows

    class _MigConn:
        def __init__(self):
            self._conn = _MigRawConn()
            self.scripts = []

        def executescript(self, s):
            self.scripts.append(s)

        def execute(self, sql, params=None):
            if "FROM schema_migrations" in sql:
                return _MigCursor([{"version": v} for v in sorted(applied)])
            return _MigCursor([])

    conn = _MigConn()
    first = apply_migrations(conn)
    assert "0001_baseline_schema.sql" in first
    second = apply_migrations(conn)
    assert second == []
