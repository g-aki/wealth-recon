"""Isolated Demo DB status & reset endpoints (gated behind ENABLE_DEMO_DB=1)."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException

from app.db import (
    get_current_db_mode,
    get_demo_db_name,
    is_demo_db_available,
    reset_db_mode,
    set_db_mode,
)
from app.demo_seed import reset_demo_database

router = APIRouter()


@router.get("/api/demo/status")
def demo_status():
    available = is_demo_db_available()
    return {
        "enabled": available,
        "active_mode": get_current_db_mode(),
        "demo_db_name": get_demo_db_name() if available else None,
    }


@router.post("/api/demo/reset")
def demo_reset():
    if not is_demo_db_available():
        raise HTTPException(
            status_code=403,
            detail="Demo DB is disabled. Set ENABLE_DEMO_DB=1 and DEMO_DATABASE_URL to a separate database.",
        )
    token = set_db_mode("demo")
    try:
        user_id = reset_demo_database()
        return {"reset": True, "mode": "demo", "user_id": user_id}
    finally:
        reset_db_mode(token)
