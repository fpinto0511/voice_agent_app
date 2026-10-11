"""stream_speech against a fake ElevenLabs (httpx.MockTransport): the request, the retry rule and failures (FR-ST-10, FR-ST-15)."""

import json
import threading

import httpx
import pytest

from app.elevenlabs import ElevenLabsClient, SpeechClient, TtsError


class Upstream:
    """Plays one scripted reply per call: a status code, an exception to raise, or a ready httpx.Response."""

    def __init__(self, *replies):
        self.replies = list(replies)
        self.requests: list[httpx.Request] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        reply = self.replies[len(self.requests) - 1]
        if isinstance(reply, Exception):
            raise reply
        if isinstance(reply, int):
            return httpx.Response(reply, content=b"audio" if reply == 200 else b"")
        return reply

    @property
    def calls(self) -> int:
        return len(self.requests)


class BrokenStream(httpx.SyncByteStream):
    """One good chunk, then the connection drops."""

    def __iter__(self):
        yield b"first"
        raise httpx.ReadError("connection dropped")


class GatedStream(httpx.SyncByteStream):
    """One chunk at once, the next only after the test opens the gate."""

    def __init__(self):
        self.gate = threading.Event()

    def __iter__(self):
        yield b"first"
        assert self.gate.wait(timeout=5), "the test never opened the gate"
        yield b"second"


def make_client(upstream, voice="voice-a", model="eleven_flash_v2_5", fmt="mp3_44100_64"):
    eleven = ElevenLabsClient("test-key", 15, transport=httpx.MockTransport(upstream))
    return SpeechClient(eleven, voice, model, fmt)


def test_the_request_follows_the_elevenlabs_streaming_format():
    upstream = Upstream(200)
    list(make_client(upstream).stream_speech("Hello there"))
    request = upstream.requests[0]
    assert request.method == "POST"
    assert request.url.host == "api.elevenlabs.io"
    assert request.url.path == "/v1/text-to-speech/voice-a/stream"
    assert request.url.params["output_format"] == "mp3_44100_64"
    assert request.headers["xi-api-key"] == "test-key"
    assert json.loads(request.content) == {"text": "Hello there", "model_id": "eleven_flash_v2_5"}


def test_changing_the_voice_id_changes_the_upstream_url():
    upstream = Upstream(200)
    list(make_client(upstream, voice="voice-b").stream_speech("Hi"))
    assert upstream.requests[0].url.path == "/v1/text-to-speech/voice-b/stream"


def test_changing_model_and_format_changes_the_upstream_call():
    upstream = Upstream(200)
    list(make_client(upstream, model="eleven_multilingual_v2", fmt="mp3_22050_32").stream_speech("Hi"))
    assert json.loads(upstream.requests[0].content)["model_id"] == "eleven_multilingual_v2"
    assert upstream.requests[0].url.params["output_format"] == "mp3_22050_32"


def test_the_audio_chunks_are_passed_through():
    assert list(make_client(Upstream(200)).stream_speech("Hi")) == [b"audio"]


def test_the_first_chunk_arrives_before_the_upstream_has_finished():
    stream = GatedStream()
    chunks = make_client(Upstream(httpx.Response(200, stream=stream))).stream_speech("Hi")
    assert next(chunks) == b"first"
    assert not stream.gate.is_set()  # the upstream is still sending
    stream.gate.set()
    assert list(chunks) == [b"second"]


def test_a_429_is_retried_once():
    upstream = Upstream(429, 200)
    assert list(make_client(upstream).stream_speech("Hi")) == [b"audio"]
    assert upstream.calls == 2


def test_a_5xx_is_retried_once():
    upstream = Upstream(503, 200)
    assert list(make_client(upstream).stream_speech("Hi")) == [b"audio"]
    assert upstream.calls == 2


def test_a_network_error_before_the_first_byte_is_retried_once():
    upstream = Upstream(httpx.ConnectError("no route"), 200)
    assert list(make_client(upstream).stream_speech("Hi")) == [b"audio"]
    assert upstream.calls == 2


def test_two_failures_in_a_row_raise_tts_error_after_exactly_two_calls():
    upstream = Upstream(500, 500, 200)
    with pytest.raises(TtsError):
        list(make_client(upstream).stream_speech("Hi"))
    assert upstream.calls == 2


@pytest.mark.parametrize("status", [401, 422])
def test_a_4xx_other_than_429_is_not_retried(status):
    upstream = Upstream(status, 200)
    with pytest.raises(TtsError):
        list(make_client(upstream).stream_speech("Hi"))
    assert upstream.calls == 1


def test_a_failure_after_the_first_byte_is_not_retried():
    upstream = Upstream(httpx.Response(200, stream=BrokenStream()), 200)
    chunks = make_client(upstream).stream_speech("Hi")
    assert next(chunks) == b"first"
    with pytest.raises(TtsError):
        next(chunks)
    assert upstream.calls == 1


def test_an_empty_audio_stream_is_a_failure():
    with pytest.raises(TtsError):
        list(make_client(Upstream(httpx.Response(200, content=b""), httpx.Response(200, content=b""))).stream_speech("Hi"))


def test_the_api_key_is_not_in_the_error():
    with pytest.raises(TtsError) as caught:
        list(make_client(Upstream(401)).stream_speech("Hi"))
    assert "test-key" not in str(caught.value)


class FailsBeforeFirstByte(httpx.SyncByteStream):
    """A 200 whose body breaks before any audio arrives."""

    def __iter__(self):
        raise httpx.ReadError("connection dropped")
        yield b""


class ClosableStream(httpx.SyncByteStream):
    def __init__(self):
        self.closed = False

    def __iter__(self):
        yield b"first"
        yield b"second"

    def close(self):
        self.closed = True


def test_a_read_error_after_a_200_but_before_the_first_byte_is_retried_once():
    upstream = Upstream(httpx.Response(200, stream=FailsBeforeFirstByte()), 200)
    assert list(make_client(upstream).stream_speech("Hi")) == [b"audio"]
    assert upstream.calls == 2


def test_two_read_errors_before_the_first_byte_raise_tts_error():
    broken = lambda: httpx.Response(200, stream=FailsBeforeFirstByte())
    upstream = Upstream(broken(), broken())
    with pytest.raises(TtsError):
        list(make_client(upstream).stream_speech("Hi"))
    assert upstream.calls == 2


def test_other_httpx_errors_become_tts_error_not_a_500():
    class Odd(httpx.SyncByteStream):
        def __iter__(self):
            yield b"first"
            raise httpx.StreamClosed()

    chunks = make_client(Upstream(httpx.Response(200, stream=Odd()))).stream_speech("Hi")
    assert next(chunks) == b"first"
    with pytest.raises(TtsError):
        next(chunks)


def test_closing_the_chunks_closes_the_upstream_response():
    stream = ClosableStream()
    chunks = make_client(Upstream(httpx.Response(200, stream=stream))).stream_speech("Hi")
    next(chunks)
    chunks.close()
    assert stream.closed
