"""POST /api/transcribe (FR-BE-1, FR-ST-2, FR-ST-3, FR-BE-52, NFR-BE-12, NFR-BE-4) against a fake ElevenLabs."""

import json
import logging
import re

import httpx
import pytest
from fastapi.testclient import TestClient

from app.deps import get_elevenlabs
from app.elevenlabs import ElevenLabsClient
from app.main import create_app
from app.settings import get_settings

FAKE_KEY = "fake-key-do-not-leak"
AUDIO = b"x" * 5_000
CAP = 80_000


class Upstream:
    """A fake ElevenLabs: answers each request with the next scripted (status, json body) and records the requests."""

    def __init__(self, *script: tuple[int, dict]):
        self.script = list(script)
        self.requests: list[httpx.Request] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        status, body = self.script[len(self.requests) - 1]
        return httpx.Response(status, json=body)


def hello():
    return 200, {"text": "hello"}


def make_client(handler) -> TestClient:
    app = create_app()
    eleven = ElevenLabsClient(FAKE_KEY, 15, transport=httpx.MockTransport(handler))
    app.dependency_overrides[get_elevenlabs] = lambda: eleven
    return TestClient(app)


def transcribe(client, audio=AUDIO, content_type="audio/webm;codecs=opus"):
    return client.post("/api/transcribe", content=audio, headers={"content-type": content_type})


def test_returns_the_text_and_asks_scribe_v2_in_english():
    upstream = Upstream(hello())
    response = transcribe(make_client(upstream))
    assert response.status_code == 200
    assert response.json() == {"text": "hello"}
    (request,) = upstream.requests
    assert request.url == "https://api.elevenlabs.io/v1/speech-to-text"
    assert b'name="model_id"\r\n\r\nscribe_v2' in request.content
    assert b'name="language_code"\r\n\r\nen' in request.content
    assert AUDIO in request.content
    assert b"audio/webm" in request.content  # the clip keeps the content type the browser gave it


def test_an_empty_transcript_is_422_no_speech():
    response = transcribe(make_client(Upstream((200, {"text": "  "}))))
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "no_speech"


def test_a_clip_below_the_minimum_size_is_no_speech_without_calling_upstream():
    upstream = Upstream()
    response = transcribe(make_client(upstream), audio=b"x" * 799)
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "no_speech"
    assert upstream.requests == []


def test_a_clip_of_exactly_the_cap_passes():
    upstream = Upstream(hello())
    assert transcribe(make_client(upstream), audio=b"x" * CAP).status_code == 200
    assert len(upstream.requests) == 1


def test_a_clip_one_byte_over_the_cap_is_413_invalid_input_without_calling_upstream():
    upstream = Upstream()
    response = transcribe(make_client(upstream), audio=b"x" * (CAP + 1))
    assert response.status_code == 413
    assert response.json()["error"]["code"] == "invalid_input"
    assert upstream.requests == []


def test_the_cap_comes_from_the_config(monkeypatch):
    monkeypatch.setenv("TRANSCRIBE_MAX_BYTES", "2000")
    upstream = Upstream(hello())
    client = make_client(upstream)
    assert transcribe(client, audio=b"x" * 2001).status_code == 413
    assert transcribe(client, audio=b"x" * 2000).status_code == 200


def test_a_body_without_a_content_length_is_still_capped():
    # A chunked upload has no Content-Length, so the size is counted while reading.
    upstream = Upstream()

    def chunks():
        yield b"x" * CAP
        yield b"x"

    response = make_client(upstream).post("/api/transcribe", content=chunks(), headers={"content-type": "audio/webm"})
    assert response.status_code == 413
    assert upstream.requests == []


@pytest.mark.parametrize("content_type", ["application/json", "text/plain", "image/png"])
def test_a_non_audio_content_type_is_422_invalid_input(content_type):
    upstream = Upstream()
    response = transcribe(make_client(upstream), content_type=content_type)
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "invalid_input"
    assert upstream.requests == []


def test_a_429_then_success_succeeds_with_two_upstream_calls():
    upstream = Upstream((429, {}), hello())
    response = transcribe(make_client(upstream))
    assert response.status_code == 200
    assert len(upstream.requests) == 2


def test_a_500_twice_is_502_stt_unavailable():
    upstream = Upstream((500, {}), (500, {}))
    response = transcribe(make_client(upstream))
    assert response.status_code == 502
    assert response.json()["error"]["code"] == "stt_unavailable"
    assert len(upstream.requests) == 2


def test_a_4xx_other_than_429_is_not_retried():
    upstream = Upstream((401, {"detail": "bad key"}))
    response = transcribe(make_client(upstream))
    assert response.status_code == 502
    assert response.json()["error"]["code"] == "stt_unavailable"
    assert len(upstream.requests) == 1


def test_a_network_failure_is_502_stt_unavailable():
    def fail(request):
        raise httpx.ConnectTimeout("timed out")

    response = transcribe(make_client(fail))
    assert response.status_code == 502
    assert response.json()["error"]["code"] == "stt_unavailable"


def test_the_client_timeout_is_the_configured_value():
    assert get_settings().ELEVENLABS_TIMEOUT_SECONDS == 15
    assert create_app().state.elevenlabs.client.timeout == httpx.Timeout(15)


def test_the_client_timeout_follows_the_config(monkeypatch):
    monkeypatch.setenv("ELEVENLABS_TIMEOUT_SECONDS", "4")
    assert create_app().state.elevenlabs.client.timeout == httpx.Timeout(4)


def test_the_response_carries_server_timing():
    response = transcribe(make_client(Upstream(hello())))
    assert re.fullmatch(r"stt;dur=\d+(\.\d+)?", response.headers["server-timing"])


def test_the_key_is_sent_upstream_but_never_appears_in_a_response_or_log(caplog):
    caplog.set_level(logging.DEBUG)
    upstream = Upstream(hello(), (500, {}), (500, {}))
    client = make_client(upstream)
    ok = transcribe(client)
    failed = transcribe(client)
    assert upstream.requests[0].headers["xi-api-key"] == FAKE_KEY
    for response in (ok, failed):
        assert FAKE_KEY not in response.text
        assert FAKE_KEY not in json.dumps(dict(response.headers))
    assert FAKE_KEY not in caplog.text


def test_the_eleventh_call_in_a_minute_is_429_rate_limited_and_never_reaches_upstream():
    upstream = Upstream(*[hello()] * 10)
    client = make_client(upstream)
    for _ in range(10):
        assert transcribe(client).status_code == 200
    response = transcribe(client)
    assert response.status_code == 429
    assert response.json()["error"]["code"] == "rate_limited"
    assert len(upstream.requests) == 10


def test_a_rejected_clip_uses_up_no_quota():
    client = make_client(Upstream(*[hello()] * 10))
    for _ in range(15):
        assert transcribe(client, content_type="text/plain").status_code == 422
    for _ in range(10):
        assert transcribe(client).status_code == 200


def test_a_clip_of_exactly_the_minimum_size_goes_upstream():
    upstream = Upstream(hello())
    assert transcribe(make_client(upstream), audio=b"x" * 800).status_code == 200
    assert len(upstream.requests) == 1


@pytest.mark.parametrize("body", [b"not json", b"[1, 2]", b'"text"'])
def test_a_200_with_a_body_that_is_not_a_json_object_is_502_stt_unavailable(body):
    client = make_client(lambda request: httpx.Response(200, content=body))
    response = transcribe(client)
    assert response.status_code == 502
    assert response.json()["error"]["code"] == "stt_unavailable"


def test_the_502_log_line_names_the_upstream_status_and_nothing_secret(caplog):
    caplog.set_level(logging.INFO)
    upstream = Upstream((403, {"detail": "unusual activity"}))
    transcribe(make_client(upstream), audio=b"y" * 5_000)
    (line,) = [json.loads(r.getMessage()) for r in caplog.records if r.name == "app.routes.transcribe"]
    assert line["status"] == "stt_unavailable"
    assert line["reason"] == "ElevenLabs returned HTTP 403"
    assert "unusual activity" not in caplog.text
    assert "yyyy" not in caplog.text
    assert FAKE_KEY not in caplog.text


def test_a_network_failure_log_line_names_the_exception_type(caplog):
    caplog.set_level(logging.INFO)

    def fail(request):
        raise httpx.ConnectTimeout("timed out")

    transcribe(make_client(fail))
    (line,) = [json.loads(r.getMessage()) for r in caplog.records if r.name == "app.routes.transcribe"]
    assert line["reason"] == "ElevenLabs request failed (ConnectTimeout)"


def test_the_audio_content_type_check_ignores_case():
    assert transcribe(make_client(Upstream(hello())), content_type="Audio/WebM").status_code == 200
