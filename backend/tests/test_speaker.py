"""The LRU cache, the daily character budget and failure handling around the TTS client (FR-ST-13, FR-ST-14, FR-ST-15)."""

import threading
import time

import pytest

from app.elevenlabs import TtsError
from app.errors import ApiError
from app.speaker import Speaker

DAY = 86_400


class FakeTts:
    """Stands in for SpeechClient. Each text maps to its chunks; a TtsError in the list is raised at that point."""

    def __init__(self, voice_id="voice-a", model="model-a", output_format="mp3_a", script=None):
        self.voice_id = voice_id
        self.model = model
        self.output_format = output_format
        self.script = script or {}
        self.texts: list[str] = []

    @property
    def calls(self) -> int:
        return len(self.texts)

    def stream_speech(self, text):
        self.texts.append(text)
        for item in self.script.get(text, [text.encode()]):
            if isinstance(item, Exception):
                raise item
            yield item


class Clock:
    def __init__(self, now=10 * DAY + 3600):
        self.now = now

    def __call__(self):
        return self.now


def make_speaker(tts=None, max_entries=50, budget=10_000, clock=None):
    return Speaker(tts or FakeTts(), max_entries, budget, clock or Clock())


def play(speaker, text) -> bytes:
    return b"".join(speaker.open(text))


def test_the_first_chunk_is_available_before_the_upstream_has_finished():
    gate = threading.Event()

    class Gated(FakeTts):
        def stream_speech(self, text):
            yield b"first"
            assert gate.wait(timeout=5), "the test never opened the gate"
            yield b"second"

    chunks = make_speaker(Gated()).open("Hi")
    assert next(chunks) == b"first"
    assert not gate.is_set()
    gate.set()
    assert list(chunks) == [b"second"]


def test_a_repeated_text_is_a_cache_hit_with_no_upstream_call():
    tts = FakeTts()
    speaker = make_speaker(tts)
    assert play(speaker, "Hi") == b"Hi"
    assert play(speaker, "Hi") == b"Hi"
    assert tts.calls == 1


def test_the_51st_distinct_text_evicts_the_least_recently_used():
    tts = FakeTts()
    speaker = make_speaker(tts, max_entries=50)
    for n in range(50):
        play(speaker, f"text {n}")
    play(speaker, "text 50")  # entry 51 pushes out "text 0"
    assert tts.calls == 51
    play(speaker, "text 1")
    assert tts.calls == 51  # still cached
    play(speaker, "text 0")
    assert tts.calls == 52  # evicted, fetched again


def test_a_cache_read_refreshes_recency():
    tts = FakeTts()
    speaker = make_speaker(tts, max_entries=2)
    play(speaker, "a")
    play(speaker, "b")
    play(speaker, "a")  # "b" is now the least recently used
    play(speaker, "c")  # evicts "b", not "a"
    assert tts.calls == 3
    play(speaker, "a")
    assert tts.calls == 3
    play(speaker, "b")
    assert tts.calls == 4


def test_a_non_default_max_shifts_the_eviction_boundary():
    tts = FakeTts()
    speaker = make_speaker(tts, max_entries=3)
    for text in ("a", "b", "c", "d"):
        play(speaker, text)
    play(speaker, "a")  # evicted by "d"
    assert tts.calls == 5


@pytest.mark.parametrize("field,value", [("voice_id", "voice-b"), ("model", "model-b"), ("output_format", "mp3_b")])
def test_changing_voice_model_or_format_changes_the_cache_key(field, value):
    speaker_a = make_speaker(FakeTts())
    speaker_b = make_speaker(FakeTts(**{field: value}))
    assert speaker_a.cache_key("Hi") != speaker_b.cache_key("Hi")
    assert speaker_a.cache_key("Hi") == make_speaker(FakeTts()).cache_key("Hi")


def test_a_budget_of_100_lets_a_60_character_miss_pass_and_refuses_the_second():
    tts = FakeTts()
    speaker = make_speaker(tts, budget=100)
    play(speaker, "a" * 60)
    with pytest.raises(ApiError) as caught:
        speaker.open("b" * 60)
    assert caught.value.code == "tts_unavailable"
    assert tts.calls == 1  # the refusal made no upstream call


def test_cache_hits_do_not_use_budget():
    tts = FakeTts()
    speaker = make_speaker(tts, budget=100)
    for _ in range(5):
        play(speaker, "a" * 60)
    play(speaker, "b" * 40)  # 60 + 40 = 100: the hits cost nothing
    assert tts.calls == 2


def test_a_request_for_exactly_the_remaining_budget_passes():
    speaker = make_speaker(budget=100)
    play(speaker, "a" * 60)
    play(speaker, "b" * 40)
    with pytest.raises(ApiError):
        speaker.open("c")  # one character over


def test_the_budget_starts_over_at_midnight_utc():
    clock = Clock()
    speaker = make_speaker(budget=60, clock=clock)
    play(speaker, "a" * 60)
    with pytest.raises(ApiError):
        speaker.open("b" * 60)
    clock.now = 11 * DAY + 1
    play(speaker, "b" * 60)


def test_a_failed_call_before_the_first_byte_is_tts_unavailable_and_costs_nothing():
    tts = FakeTts(script={"x" * 60: [TtsError("ElevenLabs answered 500")]})
    speaker = make_speaker(tts, budget=100)
    with pytest.raises(ApiError) as caught:
        speaker.open("x" * 60)
    assert caught.value.code == "tts_unavailable"
    assert caught.value.status == 502
    play(speaker, "y" * 100)  # the whole budget is still there


def test_a_failure_after_the_first_byte_ends_the_stream_and_caches_nothing():
    tts = FakeTts(script={"Hi": [b"one", TtsError("dropped")]})
    speaker = make_speaker(tts)
    assert play(speaker, "Hi") == b"one"  # no exception: the stream just ends
    assert tts.calls == 1
    play(speaker, "Hi")
    assert tts.calls == 2  # not cached, so fetched again


def test_a_stream_the_client_abandons_is_not_cached():
    tts = FakeTts(script={"Hi": [b"one", b"two"]})
    speaker = make_speaker(tts)
    chunks = speaker.open("Hi")
    next(chunks)
    chunks.close()  # the browser went away
    play(speaker, "Hi")
    assert tts.calls == 2


def test_the_budget_is_charged_once_the_first_byte_has_arrived_even_if_the_stream_breaks_later():
    tts = FakeTts(script={"a" * 60: [b"one", TtsError("dropped")]})
    speaker = make_speaker(tts, budget=100)
    play(speaker, "a" * 60)
    with pytest.raises(ApiError):
        speaker.open("b" * 60)


def test_concurrent_misses_cannot_exceed_the_budget():
    release = threading.Event()

    class Slow(FakeTts):
        def stream_speech(self, text):
            self.texts.append(text)
            assert release.wait(timeout=5)
            yield b"audio"

    tts = Slow()
    speaker = make_speaker(tts, budget=100)
    outcomes = []

    def ask(n):
        try:
            outcomes.append(len(list(speaker.open(f"{n}" * 60))))
        except ApiError:
            outcomes.append("refused")

    threads = [threading.Thread(target=ask, args=(n,)) for n in range(5)]
    for t in threads:
        t.start()
    deadline = time.monotonic() + 3
    while len(outcomes) < 4 and time.monotonic() < deadline:  # four are refused while the first waits for its audio
        threading.Event().wait(0.01)
    release.set()
    for t in threads:
        t.join()
    assert outcomes.count("refused") == 4
    assert tts.calls == 1


def test_a_cache_hit_still_works_when_the_budget_is_exhausted():
    tts = FakeTts()
    speaker = make_speaker(tts, budget=60)
    play(speaker, "a" * 60)
    with pytest.raises(ApiError):
        speaker.open("b" * 10)
    assert play(speaker, "a" * 60) == b"a" * 60
    assert tts.calls == 1


def test_abandoning_a_stream_closes_the_upstream():
    closed = []

    class Tracked(FakeTts):
        def stream_speech(self, text):
            try:
                yield b"one"
                yield b"two"
            finally:
                closed.append(True)

    chunks = make_speaker(Tracked()).open("Hi")
    next(chunks)
    chunks.close()
    assert closed == [True]


def test_an_empty_upstream_refunds_the_reservation():
    class Empty(FakeTts):
        def stream_speech(self, text):
            raise TtsError("no audio")
            yield b""

    speaker = make_speaker(Empty(), budget=100)
    with pytest.raises(ApiError):
        speaker.open("a" * 100)
    assert speaker.chars_used == 0


def test_a_refund_after_midnight_leaves_the_new_days_usage_alone():
    clock = Clock()
    tts = FakeTts()
    release = threading.Event()

    def slow(text):
        assert release.wait(timeout=5)
        raise TtsError("boom")
        yield b""

    tts.stream_speech = slow
    speaker = make_speaker(tts, budget=100, clock=clock)
    outcome = []

    def ask():
        try:
            speaker.open("a" * 60)
        except ApiError:
            outcome.append("refused")

    thread = threading.Thread(target=ask)
    thread.start()
    while speaker.chars_used == 0:  # reserved, waiting for audio
        time.sleep(0.01)
    clock.now = 11 * DAY + 1
    speaker.tts = FakeTts()
    play(speaker, "b" * 30)  # first request of the new day: usage 30
    release.set()
    thread.join()
    assert outcome == ["refused"]
    assert speaker.chars_used == 30


def test_any_error_before_the_first_byte_refunds_the_reservation():
    class Odd(FakeTts):
        def stream_speech(self, text):
            raise RuntimeError("unexpected")
            yield b""

    speaker = make_speaker(Odd(), budget=100)
    with pytest.raises(RuntimeError):
        speaker.open("a" * 60)
    assert speaker.chars_used == 0
