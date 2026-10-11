"""ElevenLabs calls. The key travels only in a header and never reaches a log or an error."""

import logging
from collections.abc import Iterator

import httpx

BASE_URL = "https://api.elevenlabs.io"
TIMEOUT_SECONDS = 15  # NFR-BE-12; httpx applies it to connecting and to each read, not to the whole stream

# StreamError (e.g. a stream used after it closed) is not an HTTPError, but must not become a 500 either.
STREAM_ERRORS = (httpx.HTTPError, httpx.StreamError)

logger = logging.getLogger(__name__)


# --- Text to speech (FR-ST-10, FR-ST-15) ---


class TtsError(Exception):
    """Text-to-speech failed. The message says what, and never includes the key."""


class SpeechClient:
    def __init__(
        self,
        api_key: str,
        voice_id: str,
        model: str,
        output_format: str,
        transport: httpx.BaseTransport | None = None,
    ):
        self.voice_id = voice_id
        self.model = model
        self.output_format = output_format
        self.client = httpx.Client(
            base_url=BASE_URL, headers={"xi-api-key": api_key}, timeout=TIMEOUT_SECONDS, transport=transport
        )

    def stream_speech(self, text: str) -> Iterator[bytes]:
        """Yield MP3 chunks as ElevenLabs produces them. Raises TtsError at any point it fails.

        Up to and including the first chunk, a 429, a 5xx or a network error gets one retry. After it there is no
        retry: the caller already holds audio, so the stream just ends in a TtsError (FR-ST-15).
        """
        response, chunks, first = self.open_stream(text)
        try:
            yield first
            yield from chunks
        except STREAM_ERRORS as error:
            raise TtsError(f"The audio stream broke: {type(error).__name__}") from None
        finally:
            response.close()

    def open_stream(self, text: str) -> tuple[httpx.Response, Iterator[bytes], bytes]:
        """Send the request and read the first chunk, trying twice. Returns the open response, its chunks, the first one."""
        for attempt in (1, 2):
            response = None
            try:
                response = self.client.send(self.build_request(text), stream=True)
                if response.status_code == 200:
                    chunks = response.iter_bytes()
                    first = next((chunk for chunk in chunks if chunk), None)
                    if first is not None:
                        return response, chunks, first
                    failure = "ElevenLabs sent no audio"
                else:
                    failure = f"ElevenLabs answered {response.status_code}"
                    if response.status_code != 429 and response.status_code < 500:
                        response.close()
                        raise TtsError(failure)  # a bad request or key will not get better on a second try
            except STREAM_ERRORS as error:
                failure = f"could not get audio from ElevenLabs ({type(error).__name__})"
            if response is not None:
                response.close()
            logger.warning("text-to-speech attempt %d failed: %s", attempt, failure)
        raise TtsError(failure)

    def build_request(self, text: str) -> httpx.Request:
        return self.client.build_request(
            "POST",
            f"/v1/text-to-speech/{self.voice_id}/stream",
            params={"output_format": self.output_format},
            json={"text": text, "model_id": self.model},
        )
