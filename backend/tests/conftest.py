"""Global pytest safety guard: never allow tests to connect to the live user database."""

from __future__ import annotations

import os
import re
from typing import Optional
from urllib.parse import urlparse

import psycopg2
import pytest

# Existing unit/integration tests call mutating endpoints without the per-launch browser token.
# Dedicated security tests explicitly set REQUIRE_API_TOKEN=1 to verify enforcement.
os.environ.setdefault("REQUIRE_API_TOKEN", "0")

_FORBIDDEN_DB_NAMES = {"wealth_recon_db"}
_KV_DB_RE = re.compile(r"(?:^|\s)dbname\s*=\s*(?:'([^']*)'|\"([^\"]*)\"|(\S+))", re.IGNORECASE)


def _extract_dbname(dsn: Optional[str], kwargs: dict) -> Optional[str]:
    if kwargs.get("dbname"):
        return str(kwargs["dbname"]).strip()
    if kwargs.get("database"):
        return str(kwargs["database"]).strip()
    if dsn:
        raw = str(dsn).strip()
        if "://" in raw:
            path = (urlparse(raw).path or "").lstrip("/")
            return path.split("?")[0].strip() or None
        m = _KV_DB_RE.search(raw)
        if m:
            return (m.group(1) or m.group(2) or m.group(3) or "").strip() or None
    return None


@pytest.fixture(scope="session", autouse=True)
def block_live_database_connections():
    """Block accidental connections to wealth_recon_db during any pytest run."""
    orig_connect = psycopg2.connect

    def _guarded_connect(dsn=None, connection_factory=None, cursor_factory=None, **kwargs):
        db_name = _extract_dbname(dsn, kwargs)
        if db_name in _FORBIDDEN_DB_NAMES:
            raise RuntimeError(
                f"Refusing to connect to live database '{db_name}' during pytest. "
                "Mock DB access in unit tests or set TEST_DATABASE_URL to an isolated test DB."
            )
        return orig_connect(
            dsn=dsn,
            connection_factory=connection_factory,
            cursor_factory=cursor_factory,
            **kwargs,
        )

    psycopg2.connect = _guarded_connect
    try:
        yield
    finally:
        psycopg2.connect = orig_connect
