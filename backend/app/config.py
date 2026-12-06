from __future__ import annotations

import os
from pathlib import Path
from pydantic import BaseModel


BACKEND_DIR = Path(__file__).resolve().parent.parent


class Settings(BaseModel):
    port: int = int(os.getenv("PORT", "8001"))
    database_path: Path = Path(
        os.getenv("DATABASE_PATH", str(BACKEND_DIR / "data" / "dd_guardian.db"))
    )
    storage_dir: Path = Path(
        os.getenv("STORAGE_DIR", str(BACKEND_DIR / "data" / "storage"))
    )
    default_model_provider: str = os.getenv("DEFAULT_MODEL_PROVIDER", "offline_fallback")
    gemini_api_key: str = os.getenv("GEMINI_API_KEY", "")
    gemini_model: str = os.getenv("GEMINI_MODEL", "gemini-2.5-flash")
    openai_base_url: str = os.getenv("OPENAI_BASE_URL", "")
    openai_api_key: str = os.getenv("OPENAI_API_KEY", "")
    openai_model: str = os.getenv("OPENAI_MODEL", "")
    openai_input_mode: str = os.getenv("OPENAI_INPUT_MODE", "TEXT_ANCHOR_ONLY")
    model_timeout_seconds: float = float(os.getenv("MODEL_TIMEOUT_SECONDS", "6.0"))


def get_settings() -> Settings:
    return Settings(
        port=int(os.getenv("PORT", "8001")),
        database_path=Path(
            os.getenv("DATABASE_PATH", str(BACKEND_DIR / "data" / "dd_guardian.db"))
        ),
        storage_dir=Path(
            os.getenv("STORAGE_DIR", str(BACKEND_DIR / "data" / "storage"))
        ),
        default_model_provider=os.getenv("DEFAULT_MODEL_PROVIDER", "offline_fallback"),
        gemini_api_key=os.getenv("GEMINI_API_KEY", ""),
        gemini_model=os.getenv("GEMINI_MODEL", "gemini-2.5-flash"),
        openai_base_url=os.getenv("OPENAI_BASE_URL", ""),
        openai_api_key=os.getenv("OPENAI_API_KEY", ""),
        openai_model=os.getenv("OPENAI_MODEL", ""),
        openai_input_mode=os.getenv("OPENAI_INPUT_MODE", "TEXT_ANCHOR_ONLY"),
        model_timeout_seconds=float(os.getenv("MODEL_TIMEOUT_SECONDS", "6.0")),
    )
