from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.db import init_db
from app.fx_rates import ensure_fx_rates_seeded
from app.ingest import ingest_directory
from app.routers import ALL_ROUTERS


@asynccontextmanager
async def lifespan(_app: FastAPI):
    init_db()
    ensure_fx_rates_seeded()
    ingest_directory()
    yield


app = FastAPI(title="Wealth Recon API", version="0.2.0", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

for router in ALL_ROUTERS:
    app.include_router(router)
