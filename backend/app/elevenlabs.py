"""The ElevenLabs client: the only code that holds the API key (NFR-BE-4), plain REST with httpx, no SDK."""

import logging
from collections.abc import Callable, Iterator

import httpx

BASE_URL = "https://api.elevenlabs.io/v1"
STT_MODEL = "scribe_v2"  # FR-ST-2
STT_LANGUAGE = "en"

# StreamError (e.g. a stream used after it closed) is not an HTTPError, but must not become a 500 either.
STREAM_ERRORS = (httpx.HTTPError, httpx.StreamError)

logger = logging.getLogger(__name__)


class ElevenLabsUnavailable(Exception):
    """ElevenLabs timed out, was unreachable, or refused the call. The message never carries the key."""


TtsError = ElevenLabsUnavailable  # the same failure, named for the speech side (the speak route reports tts_unavailable)


class TryAgain(Exception):
    """Raised by one attempt to say: this failure is worth the single retry."""


def try_twice[T](attempt: Callable[[], T]) -> T:
    """Run `attempt`; if it raises TryAgain, run it once more. A second TryAgain becomes ElevenLabsUnavailable (NFR-BE-12).

    Any other failure is final, since a second try would fail the same way.
    """
    for number in (1, 2):
        try:
            return attempt()
        except TryAgain as failure:
            logger.warning("ElevenLabs attempt %d failed: %s", number, failure)
            if number == 2:
                raise ElevenLabsUnavailable(str(failure)) from None
    raise AssertionError("unreachable")


def failure_for_status(status: int) -> Exception | None:
    """None for success, TryAgain for 429 and 5xx, ElevenLabsUnavailable for any other error.

    The response body is not reported: an upstream error may echo request details.
    """
    if status < 400:
        return None
    message = f"ElevenLabs returned HTTP {status}"
    return TryAgain(message) if status == 429 or status >= 500 else ElevenLabsUnavailable(message)


class ElevenLabsClient:
    def __init__(self, api_key: str, timeout: float, transport: httpx.BaseTransport | None = None):
        self.client = httpx.Client(base_url=BASE_URL, headers={"xi-api-key": api_key}, timeout=timeout, transport=transport)

    # --- Speech to text (FR-BE-1, FR-ST-2) ---

    def transcribe(self, audio: bytes, content_type: str) -> str:
        """The text of a recorded clip, or "" when ElevenLabs heard nothing."""
        response = try_twice(
            lambda: self.post_once(
                "/speech-to-text",
                files={"file": ("clip", audio, content_type)},
                data={"model_id": STT_MODEL, "language_code": STT_LANGUAGE},
            )
        )
        try:
            text = response.json()["text"]
        except (ValueError, KeyError, TypeError):  # not JSON, not an object, or no "text"
            raise ElevenLabsUnavailable("ElevenLabs returned an unexpected body") from None
        return text.strip() if isinstance(text, str) else ""

    def post_once(self, path: str, **kwargs) -> httpx.Response:
        try:
            response = self.client.post(path, **kwargs)
        except httpx.TransportError as error:
            # Only the exception type is reported: its text could carry request details.
            raise TryAgain(f"ElevenLabs request failed ({type(error).__name__})") from None
        failure = failure_for_status(response.status_code)
        if failure:
            raise failure
        return response

    # --- Text to speech (FR-ST-10, FR-ST-15) ---

    def stream_speech(self, text: str, voice_id: str, model: str, output_format: str) -> Iterator[bytes]:
        """Yield MP3 chunks as ElevenLabs produces them. Raises ElevenLabsUnavailable at any point it fails.

        Up to and including the first chunk, a 429, a 5xx or a network error gets one retry. After it there is no
        retry: the caller already holds audio, so the stream just ends in an error (FR-ST-15).
        """
        response, chunks, first = try_twice(lambda: self.open_stream(text, voice_id, model, output_format))
        try:
            yield first
            yield from chunks
        except STREAM_ERRORS as error:
            raise ElevenLabsUnavailable(f"The audio stream broke: {type(error).__name__}") from None
        finally:
            response.close()

    def open_stream(
        self, text: str, voice_id: str, model: str, output_format: str
    ) -> tuple[httpx.Response, Iterator[bytes], bytes]:
        """One attempt: send the request and read the first chunk. The open response, its chunks and the first one."""
        request = self.client.build_request(
            "POST",
            f"/text-to-speech/{voice_id}/stream",
            params={"output_format": output_format},
            json={"text": text, "model_id": model},
        )
        response = None
        try:
            response = self.client.send(request, stream=True)
            failure = failure_for_status(response.status_code)
            if failure:
                raise failure
            chunks = response.iter_bytes()
            first = next((chunk for chunk in chunks if chunk), None)
            if first is None:
                raise TryAgain("ElevenLabs sent no audio")
            return response, chunks, first
        except STREAM_ERRORS as error:
            if response is not None:
                response.close()
            raise TryAgain(f"could not get audio from ElevenLabs ({type(error).__name__})") from None
        except Exception:
            if response is not None:
                response.close()
            raise


class SpeechClient:
    """The voice, model and output format (config values, FR-ST-10) on top of the shared client."""

    def __init__(self, eleven: ElevenLabsClient, voice_id: str, model: str, output_format: str):
        self.eleven = eleven
        self.voice_id = voice_id
        self.model = model
        self.output_format = output_format

    def stream_speech(self, text: str) -> Iterator[bytes]:
        return self.eleven.stream_speech(text, self.voice_id, self.model, self.output_format)
