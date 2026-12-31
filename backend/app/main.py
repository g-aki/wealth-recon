from contextlib import asynccontextmanager
import hmac
import logging
import os
import secrets

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from fastapi.responses import JSONResponse

from app.db import init_db, is_demo_db_available, reset_db_mode, set_db_mode
from app.fx_rates import ensure_fx_rates_seeded
from app.ingest import ingest_directory
from app.routers import ALL_ROUTERS

logger = logging.getLogger(__name__)

API_TOKEN_HEADER = "X-Wealth-Recon-Token"
_MUTATING_METHODS = {"POST", "PUT", "PATCH", "DELETE"}


def _generate_api_token() -> str:
    return os.getenv("API_AUTH_TOKEN") or secrets.token_urlsafe(32)


@asynccontextmanager
async def lifespan(app_instance: FastAPI):
    init_db()
    ensure_fx_rates_seeded()
    try:
        startup_results = ingest_directory()
        for item in startup_results:
            if item.get("status") == "error":
                logger.warning(
                    "Startup ingest skipped %s: %s",
                    item.get("filename"),
                    item.get("error"),
                )
    except Exception:
        logger.exception("Startup directory ingest failed; continuing server startup.")
    yield


app = FastAPI(title="Wealth Recon API", version="0.2.0", lifespan=lifespan)
app.state.api_auth_token = _generate_api_token()

app.add_middleware(
    TrustedHostMiddleware,
    allowed_hosts=["localhost", "127.0.0.1"],
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.middleware("http")
async def local_api_token_middleware(request: Request, call_next):
    require_token = os.getenv("REQUIRE_API_TOKEN", "1").strip().lower() not in {"0", "false", "no"}
    if (
        require_token
        and request.method in _MUTATING_METHODS
        and request.url.path.startswith("/api/")
    ):
        provided = (request.headers.get(API_TOKEN_HEADER) or "").strip()
        expected = getattr(app.state, "api_auth_token", "") or ""
        if not expected or not provided or not hmac.compare_digest(provided, expected):
            return JSONResponse(
                status_code=403,
                content={"detail": "Missing or invalid local API token"},
                headers={"Cache-Control": "no-store"},
            )
    return await call_next(request)


@app.middleware("http")
async def db_mode_middleware(request: Request, call_next):
    requested = (request.headers.get("x-db-mode") or "primary").strip().lower()
    target = "demo" if (requested == "demo" and is_demo_db_available()) else "primary"
    token = set_db_mode(target)
    try:
        response = await call_next(request)
        response.headers["X-DB-Mode-Active"] = target
        return response
    finally:
        reset_db_mode(token)


@app.get("/api/bootstrap")
def bootstrap_token():
    """Return the per-launch local API token for same-origin UI bootstrap (no-store)."""
    return JSONResponse(
        content={"api_token": app.state.api_auth_token, "header_name": API_TOKEN_HEADER},
        headers={"Cache-Control": "no-store"},
    )


for router in ALL_ROUTERS:
    app.include_router(router)
