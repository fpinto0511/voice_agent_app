from app.settings import get_settings


def test_origins_drop_whitespace_and_empty_items(monkeypatch):
    monkeypatch.setenv("ALLOWED_ORIGINS", " https://a.app , ")
    get_settings.cache_clear()
    assert get_settings().ALLOWED_ORIGINS == ["https://a.app"]


def test_origins_unset_means_none(monkeypatch):
    monkeypatch.delenv("ALLOWED_ORIGINS", raising=False)
    get_settings.cache_clear()
    assert get_settings().ALLOWED_ORIGINS == []


def test_data_path_default_resolves_from_backend(monkeypatch):
    monkeypatch.delenv("DATA_PATH", raising=False)
    assert get_settings().DATA_PATH == "data/transfermarkt-datasets.duckdb"


def test_data_path_can_be_overridden(monkeypatch):
    monkeypatch.setenv("DATA_PATH", "/tmp/other.duckdb")
    assert get_settings().DATA_PATH == "/tmp/other.duckdb"


def test_llm_defaults(monkeypatch):
    for name in (
        "LLM_PROVIDER",
        "GEMINI_MODEL",
        "GEMINI_FALLBACK_MODEL",
        "GEMINI_PRIMARY_COOLDOWN_SECONDS",
        "GEMINI_API_KEY",
        "LLM_TEMPERATURE",
        "LLM_TIMEOUT_SECONDS",
    ):
        monkeypatch.delenv(name, raising=False)
    settings = get_settings()
    assert settings.LLM_PROVIDER == "gemini"
    assert settings.GEMINI_MODEL == "gemini-3.5-flash-lite"
    assert settings.GEMINI_FALLBACK_MODEL == "gemini-3.1-flash-lite"
    assert settings.GEMINI_PRIMARY_COOLDOWN_SECONDS == 60
    assert settings.GEMINI_API_KEY == ""
    assert settings.LLM_TEMPERATURE == 0
    assert settings.LLM_TIMEOUT_SECONDS == 8


def test_llm_settings_can_be_overridden(monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "groq")
    monkeypatch.setenv("GEMINI_MODEL", "other-model")
    monkeypatch.setenv("GEMINI_FALLBACK_MODEL", "other-fallback")
    monkeypatch.setenv("GEMINI_PRIMARY_COOLDOWN_SECONDS", "0")
    monkeypatch.setenv("LLM_TEMPERATURE", "0.5")
    monkeypatch.setenv("LLM_TIMEOUT_SECONDS", "7.5")
    settings = get_settings()
    assert (settings.LLM_PROVIDER, settings.GEMINI_MODEL) == ("groq", "other-model")
    assert settings.GEMINI_FALLBACK_MODEL == "other-fallback"
    assert settings.GEMINI_PRIMARY_COOLDOWN_SECONDS == 0
    assert (settings.LLM_TEMPERATURE, settings.LLM_TIMEOUT_SECONDS) == (0.5, 7.5)


LIMIT_DEFAULTS = {
    "ASK_PER_MINUTE": 10,
    "ASK_PER_DAY": 60,
    "ASK_GLOBAL_PER_DAY": 500,
    "TRANSCRIBE_PER_MINUTE": 10,
    "TRANSCRIBE_PER_DAY": 60,
    "TRANSCRIBE_GLOBAL_PER_DAY": 500,
    "SPEAK_PER_MINUTE": 20,
    "SPEAK_PER_DAY": 120,
}


def test_rate_limit_defaults_are_the_production_values(monkeypatch):
    for name in LIMIT_DEFAULTS:
        monkeypatch.delenv(name, raising=False)
    settings = get_settings()
    assert {name: getattr(settings, name) for name in LIMIT_DEFAULTS} == LIMIT_DEFAULTS


def test_rate_limits_can_be_overridden(monkeypatch):
    for name in LIMIT_DEFAULTS:
        monkeypatch.setenv(name, "3")
    settings = get_settings()
    assert {name: getattr(settings, name) for name in LIMIT_DEFAULTS} == dict.fromkeys(LIMIT_DEFAULTS, 3)


def test_the_api_key_is_read_from_the_environment_but_not_shown_in_repr(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "secret-value")
    settings = get_settings()
    assert settings.GEMINI_API_KEY == "secret-value"
    assert "secret-value" not in repr(settings)


def test_questions_are_not_logged_unless_asked(monkeypatch):
    monkeypatch.delenv("LOG_QUESTIONS", raising=False)
    assert get_settings().LOG_QUESTIONS is False
    get_settings.cache_clear()
    monkeypatch.setenv("LOG_QUESTIONS", "1")
    assert get_settings().LOG_QUESTIONS is True
    get_settings.cache_clear()
    monkeypatch.setenv("LOG_QUESTIONS", "0")
    assert get_settings().LOG_QUESTIONS is False


def test_transcribe_defaults(monkeypatch):
    for name in ("ELEVENLABS_API_KEY", "ELEVENLABS_TIMEOUT_SECONDS", "TRANSCRIBE_MAX_BYTES"):
        monkeypatch.delenv(name, raising=False)
    settings = get_settings()
    assert settings.ELEVENLABS_API_KEY == ""
    assert settings.ELEVENLABS_TIMEOUT_SECONDS == 15
    assert settings.TRANSCRIBE_MAX_BYTES == 80_000


def test_transcribe_settings_can_be_overridden(monkeypatch):
    monkeypatch.setenv("ELEVENLABS_API_KEY", "k")
    monkeypatch.setenv("ELEVENLABS_TIMEOUT_SECONDS", "5.5")
    monkeypatch.setenv("TRANSCRIBE_MAX_BYTES", "1234")
    settings = get_settings()
    assert settings.ELEVENLABS_API_KEY == "k"
    assert (settings.ELEVENLABS_TIMEOUT_SECONDS, settings.TRANSCRIBE_MAX_BYTES) == (5.5, 1234)


def test_the_elevenlabs_key_is_not_in_the_settings_repr(monkeypatch):
    monkeypatch.setenv("ELEVENLABS_API_KEY", "secret-value")
    assert "secret-value" not in repr(get_settings())
