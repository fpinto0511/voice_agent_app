"""Per-IP rate limits and daily caps (FR-BE-50, FR-BE-51, FR-BE-54), kept in memory.

Each Cloud Run instance counts for itself, so with several instances the real limits are a multiple of the
configured ones (NFR-BE-9). A refused request uses up no quota, so a client that keeps retrying is not locked out longer.
"""

import math
import threading
import time
from collections import deque
from collections.abc import Callable
from dataclasses import dataclass

from fastapi import Request

from app.errors import ApiError
from app.settings import Settings

MINUTE = 60
DAY = 86_400  # the day is a UTC calendar day: it resets at 00:00 UTC, not 24 hours after a first request

TOO_FAST = "You're asking too fast. Wait a minute and try again."
IP_DAY_LIMIT = "You've reached today's limit from this connection. Try again tomorrow."
GLOBAL_CAP = "The demo has reached its limit for today. Please try again tomorrow."


@dataclass(frozen=True)
class Rule:
    per_minute: int
    per_day: int
    global_per_day: int | None  # None: no global cap


class Limiter:
    def __init__(self, rules: dict[str, Rule], clock: Callable[[], float] = time.time):
        self.rules = rules
        self.clock = clock
        self.lock = threading.Lock()  # sync routes run in a thread pool
        self.day: int | None = None
        self.recent: dict[tuple[str, str], deque[float]] = {}  # (endpoint, ip) -> times within the last minute
        self.today: dict[tuple[str, str], int] = {}  # (endpoint, ip) -> requests today
        self.global_today: dict[str, int] = {}  # endpoint -> requests today

    def hit(self, endpoint: str, ip: str) -> None:
        """Count one request, or raise the ApiError that refuses it. Order: per-minute, per-day, global (FR-ST-21)."""
        rule = self.rules[endpoint]
        key = (endpoint, ip)
        with self.lock:
            now = self.clock()
            self.start_new_day_if_needed(now)
            recent = self.recent.get(key, deque())  # a refused request must not create state
            while recent and recent[0] <= now - MINUTE:
                recent.popleft()
            if len(recent) >= rule.per_minute:
                raise ApiError("rate_limited", TOO_FAST, headers=retry_after(recent[0] + MINUTE - now))
            if self.today.get(key, 0) >= rule.per_day:
                raise ApiError("rate_limited", IP_DAY_LIMIT, headers=retry_after(seconds_to_midnight(now)))
            if rule.global_per_day is not None and self.global_today.get(endpoint, 0) >= rule.global_per_day:
                raise ApiError("daily_cap_reached", GLOBAL_CAP, headers=retry_after(seconds_to_midnight(now)))
            self.recent.setdefault(key, recent).append(now)
            self.today[key] = self.today.get(key, 0) + 1
            self.global_today[endpoint] = self.global_today.get(endpoint, 0) + 1

    def start_new_day_if_needed(self, now: float) -> None:
        # Dropping every counter at midnight is also what keeps memory bounded: the entries are only IPs seen today.
        if self.day != now // DAY:
            self.day = now // DAY
            self.recent.clear()
            self.today.clear()
            self.global_today.clear()

    def tracked_ips(self) -> int:
        return len({ip for _, ip in self.today})


def seconds_to_midnight(now: float) -> float:
    return (now // DAY + 1) * DAY - now


def retry_after(seconds: float) -> dict[str, str]:
    return {"Retry-After": str(math.ceil(seconds))}


def build_limiter(settings: Settings, clock: Callable[[], float] = time.time) -> Limiter:
    return Limiter(
        {
            "ask": Rule(settings.ASK_PER_MINUTE, settings.ASK_PER_DAY, settings.ASK_GLOBAL_PER_DAY),
            "transcribe": Rule(
                settings.TRANSCRIBE_PER_MINUTE, settings.TRANSCRIBE_PER_DAY, settings.TRANSCRIBE_GLOBAL_PER_DAY
            ),
            "speak": Rule(settings.SPEAK_PER_MINUTE, settings.SPEAK_PER_DAY, None),
        },
        clock,
    )


def client_ip(request: Request) -> str:
    """The caller's address. Behind Cloud Run the socket address is Google's proxy, so the forwarded header is used.

    Google's front end appends the address it saw to X-Forwarded-For, so the last entry is the one to trust and
    earlier ones may be forged by the client. Not yet verified on a deployed service (see the PR).
    """
    entries = [entry.strip() for entry in request.headers.get("x-forwarded-for", "").split(",") if entry.strip()]
    if entries:
        return entries[-1]
    return request.client.host if request.client else "unknown"
