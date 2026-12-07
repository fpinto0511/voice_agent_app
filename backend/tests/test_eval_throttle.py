import pytest

from app.agent.provider import LLMReply, LLMUnavailable
from app.agent.providers.gemini import ModelFailed
from evals.throttle import Throttle, ThrottledProvider


class FakeClock:
    """A clock that only moves when something sleeps or `tick` is called."""

    def __init__(self):
        self.now = 0.0

    def __call__(self) -> float:
        return self.now

    def sleep(self, seconds: float) -> None:
        self.now += seconds

    def tick(self, seconds: float) -> None:
        self.now += seconds


def test_calls_are_spaced_by_the_configured_interval():
    clock = FakeClock()
    throttle = Throttle(requests_per_minute=30, clock=clock, sleep=clock.sleep)  # one call every 2 seconds
    starts = []
    for _ in range(3):
        throttle.wait()
        starts.append(clock.now)
    assert starts == [0.0, 2.0, 4.0]


def test_no_wait_when_calls_are_already_far_enough_apart():
    clock = FakeClock()
    throttle = Throttle(requests_per_minute=30, clock=clock, sleep=clock.sleep)
    throttle.wait()
    clock.tick(5)
    assert throttle.wait() == 0.0
    assert clock.now == 5.0


class Flaky:
    """Fails with the given errors in order, then answers."""

    def __init__(self, errors, clock=None, seconds_per_call=0.0):
        self.errors = list(errors)
        self.calls = 0
        self.clock = clock
        self.seconds_per_call = seconds_per_call

    def generate(self, messages, tools):
        self.calls += 1
        if self.clock:
            self.clock.tick(self.seconds_per_call)
        if self.errors:
            raise self.errors.pop(0)
        return LLMReply(text="ok")


def make(provider, clock, **kwargs):
    throttle = Throttle(requests_per_minute=60, clock=clock, sleep=clock.sleep)
    return ThrottledProvider(provider, throttle, clock=clock, sleep=clock.sleep, **kwargs)


def test_a_429_is_retried_with_backoff_and_the_wait_is_counted_as_waiting():
    clock = FakeClock()
    flaky = Flaky([ModelFailed("Gemini returned HTTP 429")], clock, seconds_per_call=0.5)
    provider = make(flaky, clock, backoff=2.0)
    assert provider.generate([], []).text == "ok"
    assert flaky.calls == 2
    # 0.5 s spent inside the failed call + 2 s of backoff; the 1 s throttle gap has already passed by then
    assert provider.waited_s == pytest.approx(2.5)


def test_backoff_doubles_each_attempt():
    clock = FakeClock()
    flaky = Flaky([ModelFailed("429"), ModelFailed("429"), ModelFailed("429")])
    provider = make(flaky, clock, backoff=1.0, retries=3)
    provider.generate([], [])
    assert flaky.calls == 4
    assert provider.waited_s == pytest.approx(1.0 + 2.0 + 4.0)


def test_it_gives_up_after_the_retries_and_raises_the_provider_error():
    clock = FakeClock()
    flaky = Flaky([ModelFailed("429")] * 5)
    provider = make(flaky, clock, retries=2)
    with pytest.raises(ModelFailed):
        provider.generate([], [])
    assert flaky.calls == 3


def test_an_error_that_is_not_a_rate_limit_is_not_retried():
    clock = FakeClock()
    flaky = Flaky([LLMUnavailable("Gemini returned HTTP 400")])
    provider = make(flaky, clock)
    with pytest.raises(LLMUnavailable):
        provider.generate([], [])
    assert flaky.calls == 1


def test_throttle_sleeps_count_as_waiting_too():
    clock = FakeClock()
    provider = make(Flaky([]), clock)  # one call per second
    provider.generate([], [])
    provider.generate([], [])
    assert provider.waited_s == pytest.approx(1.0)


def test_the_wait_of_each_call_is_kept_apart():
    clock = FakeClock()
    provider = make(Flaky([]), clock)
    provider.generate([], [])
    provider.generate([], [])
    assert provider.call_waits == pytest.approx([0.0, 1.0])
