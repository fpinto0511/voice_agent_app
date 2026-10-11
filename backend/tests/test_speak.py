"""POST /api/speak through the app, with a fake ElevenLabs behind the real client (FR-BE-3, FR-BE-54, FR-ST-12, NFR-ST-2)."""

import httpx
from fastapi.testclient import TestClient

from app.elevenlabs import ElevenLabsClient, SpeechClient
from app.limits import build_limiter
from app.main import create_app
from app.settings import get_settings
from app.speaker import Speaker

ORIGIN = "https://a.app"
DAY = 86_400


class Clock:
    def __init__(self, now=10 * DAY + 3600):
        self.now = now

    def __call__(self):
        return self.now


def make_client(replies=None, clock=None, voice="voice-a") -> tuple[TestClient, list[httpx.Request]]:
    requests: list[httpx.Request] = []
    scripted = list(replies or [])

    def upstream(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        status = scripted[len(requests) - 1] if len(requests) <= len(scripted) else 200
        return httpx.Response(status, content=b"mp3-bytes" if status == 200 else b"")

    app = create_app()
    eleven = ElevenLabsClient("test-key", 15, transport=httpx.MockTransport(upstream))
    tts = SpeechClient(eleven, voice, "eleven_flash_v2_5", "mp3_44100_64")
    app.state.speaker = Speaker(tts, 50, 10_000)
    if clock is not None:
        app.state.limiter = build_limiter(get_settings(), clock)
    return TestClient(app), requests


def speak(client, text="Messi scored 12 goals.", **kwargs):
    return client.post("/api/speak", json={"text": text}, **kwargs)


def test_speak_streams_mp3_audio():
    client, _ = make_client()
    response = speak(client)
    assert response.status_code == 200
    assert response.headers["content-type"] == "audio/mpeg"
    assert response.content == b"mp3-bytes"


def test_speak_sends_the_text_to_the_configured_voice():
    client, requests = make_client(voice="voice-b")
    speak(client, "Hello")
    assert requests[0].url.path == "/v1/text-to-speech/voice-b/stream"


def test_400_characters_are_ok_and_401_is_422_invalid_input():
    client, requests = make_client()
    assert speak(client, "a" * 400).status_code == 200
    response = speak(client, "a" * 401)
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "invalid_input"
    assert len(requests) == 1  # the long text never reached ElevenLabs


def test_empty_and_missing_text_are_invalid_input():
    client, _ = make_client()
    assert speak(client, "   ").status_code == 422
    response = client.post("/api/speak", json={})
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "invalid_input"


def test_the_response_has_a_server_timing_header_for_the_first_byte():
    client, _ = make_client()
    header = speak(client).headers["server-timing"]
    name, _, duration = header.partition(";dur=")
    assert name == "ttfb"
    assert float(duration) >= 0


def test_a_cors_origin_can_read_server_timing(monkeypatch):
    monkeypatch.setenv("ALLOWED_ORIGINS", ORIGIN)
    client, _ = make_client()
    response = speak(client, headers={"Origin": ORIGIN})
    assert "Server-Timing" in response.headers["access-control-expose-headers"]


def test_the_second_identical_request_makes_no_upstream_call():
    client, requests = make_client()
    speak(client)
    again = speak(client)
    assert again.content == b"mp3-bytes"
    assert again.headers["content-type"] == "audio/mpeg"
    assert len(requests) == 1


def test_a_429_then_success_retries_once_and_plays():
    client, requests = make_client([429, 200])
    response = speak(client)
    assert response.status_code == 200
    assert len(requests) == 2


def test_two_500s_are_502_tts_unavailable_in_the_error_shape():
    client, requests = make_client([500, 500])
    response = speak(client)
    assert response.status_code == 502
    assert response.json()["error"]["code"] == "tts_unavailable"
    assert response.json()["error"]["message"]
    assert len(requests) == 2


def test_an_exhausted_budget_is_502_tts_unavailable():
    client, requests = make_client()
    client.app.state.speaker.daily_char_budget = 5
    response = speak(client, "this is longer than five")
    assert response.status_code == 502
    assert response.json()["error"]["code"] == "tts_unavailable"
    assert requests == []


def test_the_twenty_first_call_in_a_minute_is_429_rate_limited():
    client, requests = make_client(clock=Clock())
    for _ in range(20):
        assert speak(client).status_code == 200
    response = speak(client)
    assert response.status_code == 429
    assert response.json()["error"]["code"] == "rate_limited"
    assert response.headers["retry-after"] == "60"
    assert len(requests) == 1  # 19 cache hits and the refusal never reached ElevenLabs


def test_an_invalid_request_uses_no_rate_limit_quota():
    client, _ = make_client(clock=Clock())
    for _ in range(25):
        assert speak(client, "a" * 401).status_code == 422
    assert speak(client).status_code == 200


def test_the_app_builds_its_speaker_without_a_startup_hook():
    assert isinstance(create_app().state.speaker, Speaker)


def test_a_cache_hit_has_a_server_timing_header_and_works_with_the_budget_used_up():
    client, requests = make_client()
    speak(client)
    client.app.state.speaker.daily_char_budget = 0
    again = speak(client)
    assert again.status_code == 200
    assert again.headers["server-timing"].startswith("ttfb;dur=")
    assert len(requests) == 1
