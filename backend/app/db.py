import datetime
import os
from pathlib import Path
from typing import Any, Optional, Sequence

import psycopg2
from psycopg2.extras import RealDictCursor

BASE_DIR = Path(__file__).resolve().parents[2]
BACKEND_DIR = Path(__file__).resolve().parents[1]
SCHEMA_PATH = BACKEND_DIR / "schema.sql"
MIGRATIONS_DIR = BACKEND_DIR / "migrations"
ENV_PATH = BACKEND_DIR / ".env"

if ENV_PATH.exists():
    for _line in ENV_PATH.read_text(encoding="utf-8", errors="ignore").splitlines():
        _line = _line.strip()
        if not _line or _line.startswith("#") or "=" not in _line:
            continue
        _k, _v = _line.split("=", 1)
        os.environ.setdefault(_k.strip(), _v.strip().strip('"').strip("'"))

# Legacy SQLite path kept only for one-time user/metadata reference if needed
DB_PATH = BASE_DIR / "data" / "wealth_recon.db"

PG_HOST = os.getenv("PGHOST", "localhost")
PG_PORT = int(os.getenv("PGPORT", "5432"))
PG_DATABASE = os.getenv("PGDATABASE", "wealth_recon_db")
PG_USER = os.getenv("PGUSER", os.getenv("USER", "postgres"))
PG_PASSWORD = os.getenv("PGPASSWORD", "")
DATABASE_URL = os.getenv("DATABASE_URL")


def _normalize_row(row: Optional[dict]) -> Optional[dict]:
    if row is None:
        return None
    out = {}
    for k, v in row.items():
        if isinstance(v, datetime.datetime):
            out[k] = v.isoformat(sep=" ", timespec="seconds")
        elif isinstance(v, datetime.date):
            out[k] = v.isoformat()
        else:
            out[k] = v
    return out


class PgCursor:
    """Thin wrapper around psycopg2 RealDictCursor supporting SQLite-style ? placeholders and lastrowid."""

    def __init__(self, raw_cursor):
        self._cur = raw_cursor
        self.lastrowid: Optional[int] = None

    def fetchone(self) -> Optional[dict]:
        row = self._cur.fetchone()
        return _normalize_row(dict(row)) if row is not None else None

    def fetchall(self) -> list[dict]:
        rows = self._cur.fetchall()
        return [_normalize_row(dict(r)) for r in rows]  # type: ignore[misc]

    @property
    def rowcount(self) -> int:
        return self._cur.rowcount


class PgConnection:
    """PostgreSQL connection wrapper compatible with existing execute/commit/close call sites."""

    def __init__(self, raw_conn):
        self._conn = raw_conn

    def execute(self, sql: str, params: Optional[Sequence[Any]] = None) -> PgCursor:
        pg_sql = sql.replace("?", "%s")
        stripped = pg_sql.lstrip()
        upper = stripped.upper()
        is_insert = upper.startswith("INSERT INTO ") and "RETURNING " not in upper

        if is_insert:
            pg_sql = pg_sql.rstrip().rstrip(";") + " RETURNING id"

        cur = self._conn.cursor(cursor_factory=RealDictCursor)
        cur.execute(pg_sql, params if params is not None else None)
        wrapper = PgCursor(cur)
        if is_insert and cur.description:
            row = cur.fetchone()
            if row and "id" in row:
                wrapper.lastrowid = int(row["id"])
        return wrapper

    def executescript(self, script: str) -> None:
        cur = self._conn.cursor()
        cur.execute(script)

    def commit(self) -> None:
        self._conn.commit()

    def rollback(self) -> None:
        self._conn.rollback()

    def close(self) -> None:
        self._conn.close()


def get_connection(_db_path: Any = None) -> PgConnection:
    if DATABASE_URL:
        raw = psycopg2.connect(DATABASE_URL)
    else:
        kwargs: dict[str, Any] = {
            "host": PG_HOST,
            "port": PG_PORT,
            "dbname": PG_DATABASE,
            "user": PG_USER,
        }
        if PG_PASSWORD:
            kwargs["password"] = PG_PASSWORD
        raw = psycopg2.connect(**kwargs)
    return PgConnection(raw)


def apply_migrations(conn: PgConnection) -> list[str]:
    """Apply pending versioned SQL migrations from backend/migrations/ in sorted order."""
    conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS schema_migrations (
            version     TEXT PRIMARY KEY,
            applied_at  TIMESTAMPTZ NOT NULL DEFAULT NOW()
        );
        """
    )
    if not MIGRATIONS_DIR.exists():
        return []

    applied_rows = conn.execute("SELECT version FROM schema_migrations").fetchall()
    applied = {r["version"] for r in applied_rows}
    newly_applied: list[str] = []

    for mig_path in sorted(MIGRATIONS_DIR.glob("*.sql")):
        version = mig_path.name
        if version in applied:
            continue
        sql_text = mig_path.read_text(encoding="utf-8")
        if sql_text.strip():
            conn.executescript(sql_text)
        conn._conn.cursor().execute(
            "INSERT INTO schema_migrations (version) VALUES (%s) ON CONFLICT (version) DO NOTHING",
            (version,),
        )
        newly_applied.append(version)
    return newly_applied


def init_db(_db_path: Any = None) -> None:
    conn = get_connection()
    try:
        schema_sql = SCHEMA_PATH.read_text(encoding="utf-8")
        conn.executescript(schema_sql)
        apply_migrations(conn)

        row = conn.execute("SELECT COUNT(*) AS cnt FROM users").fetchone()
        if row and row["cnt"] == 0:
            conn._conn.cursor().execute(
                "INSERT INTO users (id, name, slug, email) VALUES (1, 'Default Portfolio', 'default', NULL)"
            )
            conn._conn.cursor().execute(
                "SELECT setval(pg_get_serial_sequence('users', 'id'), COALESCE((SELECT MAX(id) FROM users), 1), true)"
            )
        conn.commit()
    finally:
        conn.close()
