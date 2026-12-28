"""Tests for ContextVar multi-DB Demo mode switching, safety guards, and isolated reset."""

from __future__ import annotations

import os
from pathlib import Path
import sys
from urllib.parse import urlparse

from fastapi.testclient import TestClient
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app import db as db_mod  # noqa: E402
from app import fx_rates as fx_mod  # noqa: E402
from app.main import app  # noqa: E402


def test_demo_db_disabled_by_default_and_blocks_unsafe_targets(monkeypatch):
    client = TestClient(app, base_url="http://127.0.0.1")

    monkeypatch.setattr(db_mod, "ENABLE_DEMO_DB", False)
    monkeypatch.setattr(db_mod, "DEMO_DATABASE_URL", "")
    assert db_mod.is_demo_db_available() is False
    st = client.get("/api/demo/status")
    assert st.status_code == 200
    assert st.json() == {"enabled": False, "active_mode": "primary", "demo_db_name": None}
    assert st.headers["X-DB-Mode-Active"] == "primary"
    # Even when client requests X-DB-Mode: demo, middleware stays on primary when disabled
    st_req = client.get("/api/demo/status", headers={"X-DB-Mode": "demo"})
    assert st_req.json()["active_mode"] == "primary"
    assert st_req.headers["X-DB-Mode-Active"] == "primary"
    assert client.post("/api/demo/reset").status_code == 403

    # Safety guard refuses wealth_recon_db even when ENABLE_DEMO_DB=1
    monkeypatch.setattr(db_mod, "ENABLE_DEMO_DB", True)
    monkeypatch.setattr(db_mod, "DEMO_DATABASE_URL", "postgresql://localhost/wealth_recon_db")
    assert db_mod.is_demo_db_available() is False
    assert client.post("/api/demo/reset").status_code == 403

    # Safety guard refuses pointing demo at same DB name as DATABASE_URL
    monkeypatch.setattr(db_mod, "DATABASE_URL", "postgresql://localhost/custom_primary")
    monkeypatch.setattr(db_mod, "DEMO_DATABASE_URL", "postgresql://localhost/custom_primary")
    assert db_mod.is_demo_db_available() is False

    # Different non-primary DB enables demo mode and isolates DATA_DIR
    monkeypatch.setattr(db_mod, "DEMO_DATABASE_URL", "postgresql://localhost/wealth_recon_test")
    assert db_mod.is_demo_db_available() is True
    default_dir = Path("/tmp/main_data")
    assert db_mod.get_active_data_dir(default_dir) == default_dir
    tok = db_mod.set_db_mode("demo")
    try:
        assert db_mod.get_current_db_mode() == "demo"
        assert db_mod.get_active_data_dir(default_dir) == db_mod.DEMO_DATA_DIR
        assert db_mod.DEMO_DATA_DIR != default_dir
    finally:
        db_mod.reset_db_mode(tok)
    assert db_mod.get_current_db_mode() == "primary"


def test_demo_reset_and_header_routing_real_postgres(monkeypatch):
    test_url = os.getenv("TEST_DATABASE_URL", "").strip()
    if not test_url:
        pytest.skip("Set TEST_DATABASE_URL to test real PostgreSQL demo DB reset")
    if (urlparse(test_url).path or "").lstrip("/") == "wealth_recon_db":
        raise RuntimeError("Refusing to run demo DB test against wealth_recon_db.")

    monkeypatch.setattr(db_mod, "ENABLE_DEMO_DB", True)
    monkeypatch.setattr(db_mod, "DEMO_DATABASE_URL", test_url)
    db_mod._POOLS.pop("demo", None)
    fx_mod._FX_SEEDED_MODES.discard("demo")

    client = TestClient(app, base_url="http://127.0.0.1")

    st = client.get("/api/demo/status", headers={"X-DB-Mode": "demo"})
    assert st.status_code == 200
    assert st.json()["enabled"] is True
    assert st.json()["active_mode"] == "demo"
    assert st.headers["X-DB-Mode-Active"] == "demo"

    reset_res = client.post("/api/demo/reset", headers={"X-DB-Mode": "demo"})
    assert reset_res.status_code == 200
    assert reset_res.json()["reset"] is True
    uid = reset_res.json()["user_id"]

    ov = client.get(f"/api/dashboard/summary?user_id={uid}", headers={"X-DB-Mode": "demo"})
    assert ov.status_code == 200
    assert ov.headers["X-DB-Mode-Active"] == "demo"
    assert ov.json()["kpis"]["current_value"] == 475000.0

    bs = client.get(f"/api/balance-sheet/summary?user_id={uid}", headers={"X-DB-Mode": "demo"})
    assert bs.status_code == 200
    assert bs.json()["totals"]["net_worth_inr"] == 2743400.0

    # Clean up demo pool and restore real FX seed for other PG tests
    tok = db_mod.set_db_mode("demo")
    try:
        conn = db_mod.get_connection()
        try:
            conn.execute("TRUNCATE TABLE fx_rates")
            conn.commit()
        finally:
            conn.close()
        fx_mod.ensure_fx_rates_seeded(force=True)
    finally:
        db_mod.reset_db_mode(tok)
    demo_pool = db_mod._POOLS.pop("demo", None)
    if demo_pool is not None and not demo_pool.closed:
        demo_pool.closeall()
