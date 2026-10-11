"""The ElevenLabs client: the only code that holds the API key (NFR-BE-4), plain REST with httpx, no SDK."""

import httpx

BASE_URL = "https://api.elevenlabs.io/v1"
STT_MODEL = "scribe_v2"  # FR-ST-2
STT_LANGUAGE = "en"


class ElevenLabsUnavailable(Exception):
    """ElevenLabs timed out, was unreachable, or refused the call. The message never carries the key."""


class ElevenLabsClient:
    def __init__(self, api_key: str, timeout: float, transport: httpx.BaseTransport | None = None):
        self.client = httpx.Client(base_url=BASE_URL, headers={"xi-api-key": api_key}, timeout=timeout, transport=transport)

    def transcribe(self, audio: bytes, content_type: str) -> str:
        """The text of a recorded clip, or "" when ElevenLabs heard nothing."""
        response = self.post_with_one_retry(
            "/speech-to-text",
            files={"file": ("clip", audio, content_type)},
            data={"model_id": STT_MODEL, "language_code": STT_LANGUAGE},
        )
        try:
            text = response.json()["text"]
        except (ValueError, KeyError, TypeError):  # not JSON, not an object, or no "text"
            raise ElevenLabsUnavailable("ElevenLabs returned an unexpected body") from None
        return text.strip() if isinstance(text, str) else ""

    def post_with_one_retry(self, path: str, **kwargs) -> httpx.Response:
        """One retry on 429 or 5xx (NFR-BE-12). Other failures are final, since a second try would fail the same way."""
        for attempt in (1, 2):
            try:
                response = self.client.post(path, **kwargs)
            except httpx.TransportError as error:
                # Only the exception type is reported: its text could carry request details.
                raise ElevenLabsUnavailable(f"ElevenLabs request failed ({type(error).__name__})") from None
            status = response.status_code
            if status < 400:
                return response
            if attempt == 2 or not (status == 429 or status >= 500):
                # The response body is not reported: an upstream error may echo request details.
                raise ElevenLabsUnavailable(f"ElevenLabs returned HTTP {status}")
        raise AssertionError("unreachable")
