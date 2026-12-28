from contextlib import asynccontextmanager
import logging

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.trustedhost import TrustedHostMiddleware

from app.db import init_db, is_demo_db_available, reset_db_mode, set_db_mode
from app.fx_rates import ensure_fx_rates_seeded
from app.ingest import ingest_directory
from app.routers import ALL_ROUTERS

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(_app: FastAPI):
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

for router in ALL_ROUTERS:
    app.include_router(router)
