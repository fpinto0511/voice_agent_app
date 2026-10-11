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
    # Rate limits (FR-BE-50, FR-BE-51, FR-BE-54), in memory and so per instance. The defaults are production's;
    # dev sets lower values (FR-DP-33). /speak has no global cap: the TTS character budget guards it.
    ASK_PER_MINUTE: int
    ASK_PER_DAY: int
    ASK_GLOBAL_PER_DAY: int
    TRANSCRIBE_PER_MINUTE: int
    TRANSCRIBE_PER_DAY: int
    TRANSCRIBE_GLOBAL_PER_DAY: int
    SPEAK_PER_MINUTE: int
    SPEAK_PER_DAY: int
    # ElevenLabs (FR-BE-1). 15 s of recorder audio is about 60 KB at 32 kbps, so the cap adds a margin to that (FR-BE-52).
    ELEVENLABS_TIMEOUT_SECONDS: float
    TRANSCRIBE_MAX_BYTES: int
    GEMINI_API_KEY: str = field(repr=False)  # repr=False: a logged Settings must not show the key
    ELEVENLABS_API_KEY: str = field(repr=False)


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
        ASK_PER_MINUTE=int(os.environ.get("ASK_PER_MINUTE", "10")),
        ASK_PER_DAY=int(os.environ.get("ASK_PER_DAY", "60")),
        ASK_GLOBAL_PER_DAY=int(os.environ.get("ASK_GLOBAL_PER_DAY", "500")),
        TRANSCRIBE_PER_MINUTE=int(os.environ.get("TRANSCRIBE_PER_MINUTE", "10")),
        TRANSCRIBE_PER_DAY=int(os.environ.get("TRANSCRIBE_PER_DAY", "60")),
        TRANSCRIBE_GLOBAL_PER_DAY=int(os.environ.get("TRANSCRIBE_GLOBAL_PER_DAY", "500")),
        SPEAK_PER_MINUTE=int(os.environ.get("SPEAK_PER_MINUTE", "20")),
        SPEAK_PER_DAY=int(os.environ.get("SPEAK_PER_DAY", "120")),
        ELEVENLABS_TIMEOUT_SECONDS=float(os.environ.get("ELEVENLABS_TIMEOUT_SECONDS", "15")),
        TRANSCRIBE_MAX_BYTES=int(os.environ.get("TRANSCRIBE_MAX_BYTES", "80000")),
        GEMINI_API_KEY=os.environ.get("GEMINI_API_KEY", ""),
        ELEVENLABS_API_KEY=os.environ.get("ELEVENLABS_API_KEY", ""),
    )
