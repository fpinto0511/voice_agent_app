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
    # Text-to-speech for /speak (FR-ST-10, FR-ST-13, FR-ST-14).
    TTS_VOICE_ID: str
    TTS_MODEL: str
    TTS_OUTPUT_FORMAT: str
    TTS_CACHE_MAX_ENTRIES: int
    TTS_DAILY_CHAR_BUDGET: int  # characters per UTC day, counted on cache misses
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
        # PLACEHOLDER voice (George, a British male voice from ElevenLabs' docs). The real one is chosen by
        # listening (to-do), then set here or through TTS_VOICE_ID.
        TTS_VOICE_ID=os.environ.get("TTS_VOICE_ID", "JBFqnCBsd6RMkjVDRZzb"),
        TTS_MODEL=os.environ.get("TTS_MODEL", "eleven_flash_v2_5"),
        TTS_OUTPUT_FORMAT=os.environ.get("TTS_OUTPUT_FORMAT", "mp3_44100_64"),
        TTS_CACHE_MAX_ENTRIES=int(os.environ.get("TTS_CACHE_MAX_ENTRIES", "50")),
        # A first guess, per instance. If Flash costs about 0.5 credit per character (unverified), 600 x 30 days is
        # about 9,000 credits, just under a 10,000-credit free tier. With several instances the total is a multiple.
        TTS_DAILY_CHAR_BUDGET=int(os.environ.get("TTS_DAILY_CHAR_BUDGET", "600")),
        ELEVENLABS_API_KEY=os.environ.get("ELEVENLABS_API_KEY", ""),
    )
