import os
from dataclasses import dataclass, field
from functools import cache


@dataclass(frozen=True)
class Settings:
    # Empty means no origin is allowed, so a missing config never opens the API to every site.
    ALLOWED_ORIGINS: list[str]
    DATA_PATH: str
    LLM_PROVIDER: str
    GEMINI_MODEL: str
    GEMINI_FALLBACK_MODEL: str  # answers when GEMINI_MODEL times out, is rate limited or fails; empty turns it off
    GEMINI_PRIMARY_COOLDOWN_SECONDS: float  # after the primary fails, send calls to the fallback for this long; 0 turns it off
    LLM_TEMPERATURE: float
    LLM_TIMEOUT_SECONDS: float
    LOG_QUESTIONS: bool  # off by default: questions are user text, logged only while debugging (NFR-BE-11)
    GEMINI_API_KEY: str = field(repr=False)  # repr=False: a logged Settings must not show the key


@cache
def get_settings() -> Settings:
    origins = os.environ.get("ALLOWED_ORIGINS", "")
    return Settings(
        ALLOWED_ORIGINS=[o.strip() for o in origins.split(",") if o.strip()],
        DATA_PATH=os.environ.get("DATA_PATH", "data/transfermarkt-datasets.duckdb"),
        LLM_PROVIDER=os.environ.get("LLM_PROVIDER", "gemini"),
        # Flash-Lite models per https://ai.google.dev/gemini-api/docs/models (12 Oct 2026); the model is config, not
        # code. gemini-3.8-flash stays one GEMINI_MODEL value away, for the eval comparison.
        GEMINI_MODEL=os.environ.get("GEMINI_MODEL", "gemini-3.5-flash-lite"),
        GEMINI_FALLBACK_MODEL=os.environ.get("GEMINI_FALLBACK_MODEL", "gemini-3.1-flash-lite"),
        GEMINI_PRIMARY_COOLDOWN_SECONDS=float(os.environ.get("GEMINI_PRIMARY_COOLDOWN_SECONDS", "60")),
        LLM_TEMPERATURE=float(os.environ.get("LLM_TEMPERATURE", "0")),
        LLM_TIMEOUT_SECONDS=float(os.environ.get("LLM_TIMEOUT_SECONDS", "8")),
        LOG_QUESTIONS=os.environ.get("LOG_QUESTIONS") == "1",
        GEMINI_API_KEY=os.environ.get("GEMINI_API_KEY", ""),
    )
