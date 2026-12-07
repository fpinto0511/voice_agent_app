"""Keeps the runner under a provider's free-tier limits (FR-EV-23, NFR-EV-5).

Throttle spaces the calls. ThrottledProvider wraps a provider, spaces its calls and retries a rate limit with
backoff. Every second spent waiting or failing is added to `waited_s`, so the runner can leave it out of the
latency figures.
"""

import time
from collections.abc import Callable

from app.agent.provider import LLMProvider, LLMReply
from app.agent.providers.gemini import ModelFailed


class Throttle:
    def __init__(
        self,
        requests_per_minute: float,
        clock: Callable[[], float] = time.monotonic,
        sleep: Callable[[float], None] = time.sleep,
    ):
        self.interval = 60 / requests_per_minute
        self.clock = clock
        self.sleep = sleep
        self.next_at = 0.0

    def wait(self) -> float:
        """Block until the next call may start; returns the seconds slept."""
        waited = max(0.0, self.next_at - self.clock())
        if waited:
            self.sleep(waited)
        self.next_at = self.clock() + self.interval
        return waited


class ThrottledProvider:
    def __init__(
        self,
        provider: LLMProvider,
        throttle: Throttle,
        retries: int = 4,
        backoff: float = 5.0,
        clock: Callable[[], float] = time.monotonic,
        sleep: Callable[[float], None] = time.sleep,
    ):
        self.provider = provider
        self.throttle = throttle
        self.retries = retries
        self.backoff = backoff
        self.clock = clock
        self.sleep = sleep
        self.waited_s = 0.0
        self.call_waits: list[float] = []  # the waiting of each generate call, so a trace step can leave it out

    def generate(self, messages: list[dict], tools: list[dict]) -> LLMReply:
        waited_before = self.waited_s
        try:
            return self.try_generate(messages, tools)
        finally:
            self.call_waits.append(self.waited_s - waited_before)

    def try_generate(self, messages: list[dict], tools: list[dict]) -> LLMReply:
        for attempt in range(self.retries + 1):
            self.waited_s += self.throttle.wait()
            started = self.clock()
            try:
                return self.provider.generate(messages, tools)
            except ModelFailed:  # rate limit, timeout or 5xx: worth another try; any other error is final
                self.waited_s += self.clock() - started
                if attempt == self.retries:
                    raise
                delay = self.backoff * 2**attempt
                self.sleep(delay)
                self.waited_s += delay
        raise AssertionError("unreachable")
