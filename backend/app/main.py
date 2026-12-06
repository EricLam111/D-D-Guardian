from __future__ import annotations

from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from app.api.audit import router as audit_router
from app.api.evidence import router as evidence_router
from app.api.gate import router as gate_router
from app.api.radar import router as radar_router
from app.api.settings import router as settings_router
from app.config import get_settings
from app.db.seed import seed_database


@asynccontextmanager
async def lifespan(_app: FastAPI):
    settings = get_settings()
    settings.storage_dir.mkdir(parents=True, exist_ok=True)
    seed_database(settings.database_path, settings.storage_dir, force_reset=False)
    yield


app = FastAPI(
    title="D&D Guardian API",
    description="Deterministic Demurrage & Detention Shield, Contemporaneous Evidence Locker & Dispute Agent",
    version="0.1.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

settings = get_settings()
settings.storage_dir.mkdir(parents=True, exist_ok=True)
app.mount("/static", StaticFiles(directory=str(settings.storage_dir)), name="static")

app.include_router(settings_router)
app.include_router(radar_router)
app.include_router(audit_router)
app.include_router(gate_router)
app.include_router(evidence_router)


@app.get("/health")
def health():
    return {"status": "ok"}
