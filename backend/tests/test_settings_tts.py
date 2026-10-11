from app.settings import get_settings


def test_tts_defaults(monkeypatch):
    for name in (
        "ELEVENLABS_API_KEY",
        "TTS_VOICE_ID",
        "TTS_MODEL",
        "TTS_OUTPUT_FORMAT",
        "TTS_CACHE_MAX_ENTRIES",
        "TTS_DAILY_CHAR_BUDGET",
    ):
        monkeypatch.delenv(name, raising=False)
    settings = get_settings()
    assert settings.ELEVENLABS_API_KEY == ""
    assert settings.TTS_VOICE_ID  # a placeholder until the voice is chosen by listening
    assert settings.TTS_MODEL == "eleven_flash_v2_5"
    assert settings.TTS_OUTPUT_FORMAT == "mp3_44100_64"
    assert settings.TTS_CACHE_MAX_ENTRIES == 50
    assert settings.TTS_DAILY_CHAR_BUDGET == 1500


def test_tts_values_can_be_overridden(monkeypatch):
    monkeypatch.setenv("TTS_VOICE_ID", "voice-b")
    monkeypatch.setenv("TTS_CACHE_MAX_ENTRIES", "3")
    monkeypatch.setenv("TTS_DAILY_CHAR_BUDGET", "100")
    settings = get_settings()
    assert settings.TTS_VOICE_ID == "voice-b"
    assert settings.TTS_CACHE_MAX_ENTRIES == 3
    assert settings.TTS_DAILY_CHAR_BUDGET == 100


def test_the_elevenlabs_key_stays_out_of_the_settings_repr(monkeypatch):
    monkeypatch.setenv("ELEVENLABS_API_KEY", "secret-key-123")
    assert "secret-key-123" not in repr(get_settings())
