"""Text to speech with an in-memory LRU cache and a daily character budget (FR-ST-13, FR-ST-14, FR-ST-15).

Each Cloud Run instance has its own cache and budget (as with the rate limits, NFR-BE-9).
"""

import hashlib
import logging
import threading
import time
from collections import OrderedDict
from collections.abc import Callable, Iterator

from app.elevenlabs import ElevenLabsClient, SpeechClient, TtsError
from app.errors import ApiError
from app.settings import Settings

DAY = 86_400  # the budget day is a UTC calendar day, like the rate limits

logger = logging.getLogger(__name__)


class Speaker:
    def __init__(
        self,
        tts: SpeechClient,
        max_entries: int,
        daily_char_budget: int,
        clock: Callable[[], float] = time.time,
    ):
        self.tts = tts
        self.max_entries = max_entries
        self.daily_char_budget = daily_char_budget
        self.clock = clock
        self.lock = threading.Lock()  # sync routes run in a thread pool
        self.cache: OrderedDict[str, bytes] = OrderedDict()  # least recently used first
        self.day: int | None = None
        self.chars_used = 0

    def open(self, text: str) -> Iterator[bytes]:
        """Start the audio for `text` and return its chunks, the first one already received.

        A cache hit costs nothing. A miss needs budget, calls ElevenLabs and, if the stream completes, is cached.
        Raises ApiError tts_unavailable when the budget is used up or ElevenLabs fails before the first byte.
        """
        key = self.cache_key(text)
        with self.lock:
            if key in self.cache:
                self.cache.move_to_end(key)
                return iter([self.cache[key]])
            day = self.reserve(text)  # check and charge in one step, so concurrent misses cannot overspend

        chunks = self.tts.stream_speech(text)
        try:
            first = next(chunks)
        except TtsError as error:
            self.refund(text, day)  # a failed call costs nothing
            logger.warning("text-to-speech failed before any audio: %s", error)
            raise ApiError("tts_unavailable", "Speech is unavailable right now. The answer is shown as text.") from None
        except Exception:
            self.refund(text, day)
            raise
        return self.relay(key, first, chunks)

    def relay(self, key: str, first: bytes, chunks: Iterator[bytes]) -> Iterator[bytes]:
        """Pass the audio on, and cache it only if the whole stream arrived."""
        audio = [first]
        try:
            yield first
            for chunk in chunks:
                audio.append(chunk)
                yield chunk
        except TtsError as error:
            logger.warning("text-to-speech stopped after the first byte: %s", error)
            return  # no retry; the browser holds a partial clip and offers replay (FR-ST-15)
        finally:
            chunks.close()  # also when the browser goes away: this closes the ElevenLabs response
        self.remember(key, b"".join(audio))

    def remember(self, key: str, audio: bytes) -> None:
        with self.lock:
            self.cache[key] = audio
            self.cache.move_to_end(key)
            while len(self.cache) > self.max_entries:
                self.cache.popitem(last=False)

    def reserve(self, text: str) -> int:
        """Take len(text) from today's budget, or refuse. Returns the day charged. Call with the lock held."""
        today = int(self.clock() // DAY)
        if self.day != today:
            self.day = today
            self.chars_used = 0
        if self.chars_used + len(text) > self.daily_char_budget:
            raise ApiError("tts_unavailable", "Today's speech allowance is used up. The answer is shown as text.")
        self.chars_used += len(text)
        return today

    def refund(self, text: str, day: int) -> None:
        with self.lock:
            if day == self.day:  # after midnight the charge is already gone with the old day's count
                self.chars_used -= len(text)

    def cache_key(self, text: str) -> str:
        parts = (text, self.tts.voice_id, self.tts.model, self.tts.output_format)
        return hashlib.sha256("\0".join(parts).encode()).hexdigest()


def build_speaker(settings: Settings, eleven: ElevenLabsClient) -> Speaker:
    tts = SpeechClient(eleven, settings.TTS_VOICE_ID, settings.TTS_MODEL, settings.TTS_OUTPUT_FORMAT)
    return Speaker(tts, settings.TTS_CACHE_MAX_ENTRIES, settings.TTS_DAILY_CHAR_BUDGET)
