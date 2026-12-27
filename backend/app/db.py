import datetime
import os
from pathlib import Path
import re
import threading
from typing import Any, Optional, Sequence

import psycopg2
from psycopg2 import pool as pg_pool
from psycopg2.extras import RealDictCursor, execute_batch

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


def _translate_placeholders(sql: str) -> str:
    """Replace SQLite-style ? bind placeholders with %s outside string literals, quoted identifiers, and comments."""
    if "?" not in sql:
        return sql
    out: list[str] = []
    i = 0
    n = len(sql)
    while i < n:
        ch = sql[i]
        if ch == "'" or ch == '"':
            quote = ch
            out.append(ch)
            i += 1
            while i < n:
                c = sql[i]
                out.append(c)
                i += 1
                if c == quote:
                    if i < n and sql[i] == quote:
                        out.append(sql[i])
                        i += 1
                    else:
                        break
        elif ch == "-" and i + 1 < n and sql[i + 1] == "-":
            end = sql.find("\n", i)
            if end == -1:
                out.append(sql[i:])
                break
            out.append(sql[i : end + 1])
            i = end + 1
        elif ch == "/" and i + 1 < n and sql[i + 1] == "*":
            end = sql.find("*/", i + 2)
            if end == -1:
                out.append(sql[i:])
                break
            out.append(sql[i : end + 2])
            i = end + 2
        elif ch == "?":
            out.append("%s")
            i += 1
        else:
            out.append(ch)
            i += 1
    return "".join(out)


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

    def __init__(self, raw_conn, pool: Optional[pg_pool.ThreadedConnectionPool] = None):
        self._conn = raw_conn
        self._pool = pool
        self._closed = False

    def __enter__(self) -> "PgConnection":
        return self

    def __exit__(self, exc_type, _exc_val, _exc_tb) -> None:
        if exc_type is not None:
            self.rollback()
        self.close()

    def execute(self, sql: str, params: Optional[Sequence[Any]] = None) -> PgCursor:
        pg_sql = _translate_placeholders(sql)
        stripped = pg_sql.lstrip()
        upper = stripped.upper()
        is_insert = (
            upper.startswith("INSERT INTO ")
            and not re.search(r"\bRETURNING\b", upper)
            and not re.search(r"\bON\s+CONFLICT\b", upper)
        )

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

    def executemany(self, sql: str, params_seq: Sequence[Sequence[Any]]) -> None:
        if not params_seq:
            return
        pg_sql = _translate_placeholders(sql)
        cur = self._conn.cursor()
        execute_batch(cur, pg_sql, params_seq, page_size=200)

    def executescript(self, script: str) -> None:
        cur = self._conn.cursor()
        cur.execute(script)

    def commit(self) -> None:
        self._conn.commit()

    def rollback(self) -> None:
        if not self._conn.closed:
            self._conn.rollback()

    def close(self) -> None:
        if self._closed:
            return
        self._closed = True
        if self._pool is not None:
            try:
                if not self._conn.closed:
                    self._conn.rollback()
                self._pool.putconn(self._conn)
            except Exception:
                self._conn.close()
            finally:
                _POOL_SEM.release()
        else:
            self._conn.close()


_POOL: Optional[pg_pool.ThreadedConnectionPool] = None
_POOL_LOCK = threading.Lock()
_POOL_MAX = 32
_POOL_SEM = threading.BoundedSemaphore(_POOL_MAX)


def _get_pool() -> pg_pool.ThreadedConnectionPool:
    global _POOL
    if _POOL is None or _POOL.closed:
        with _POOL_LOCK:
            if _POOL is None or _POOL.closed:
                if DATABASE_URL:
                    _POOL = pg_pool.ThreadedConnectionPool(1, _POOL_MAX, dsn=DATABASE_URL)
                else:
                    kwargs: dict[str, Any] = {
                        "host": PG_HOST,
                        "port": PG_PORT,
                        "dbname": PG_DATABASE,
                        "user": PG_USER,
                    }
                    if PG_PASSWORD:
                        kwargs["password"] = PG_PASSWORD
                    _POOL = pg_pool.ThreadedConnectionPool(1, _POOL_MAX, **kwargs)
    return _POOL


def get_connection(_db_path: Any = None) -> PgConnection:
    conn_pool = _get_pool()
    if _POOL_SEM.acquire(timeout=10):
        try:
            return PgConnection(conn_pool.getconn(), pool=conn_pool)
        except Exception:
            _POOL_SEM.release()
            raise
    # Fallback unpooled connection if pool is saturated
    if DATABASE_URL:
        return PgConnection(psycopg2.connect(DATABASE_URL))
    kwargs: dict[str, Any] = {
        "host": PG_HOST,
        "port": PG_PORT,
        "dbname": PG_DATABASE,
        "user": PG_USER,
    }
    if PG_PASSWORD:
        kwargs["password"] = PG_PASSWORD
    return PgConnection(psycopg2.connect(**kwargs))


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
        conn.commit()
    finally:
        conn.close()
