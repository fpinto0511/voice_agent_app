import pytest

from app.errors import ApiError
from app.limits import Limiter, Rule, build_limiter, client_ip
from app.settings import get_settings

DAY = 86_400
ASK = Rule(per_minute=10, per_day=60, global_per_day=500)


class Clock:
    def __init__(self, now=10 * DAY + 3600):  # 01:00 UTC, so a minute is never near midnight
        self.now = now

    def __call__(self):
        return self.now


@pytest.fixture
def clock():
    return Clock()


def limiter(clock, rule=ASK, endpoint="ask"):
    return Limiter({endpoint: rule}, clock)


def refused(lim, endpoint="ask", ip="1.1.1.1"):
    """The ApiError a hit raises, or None when it passes."""
    try:
        lim.hit(endpoint, ip)
    except ApiError as error:
        return error
    return None


# --- per minute ---


def test_ten_asks_in_a_minute_pass_and_the_eleventh_is_rate_limited(clock):
    lim = limiter(clock)
    for _ in range(10):
        assert refused(lim) is None
    error = refused(lim)
    assert (error.code, error.status) == ("rate_limited", 429)


def test_the_minute_window_frees_after_sixty_seconds(clock):
    lim = limiter(clock)
    for _ in range(10):
        lim.hit("ask", "1.1.1.1")
    clock.now += 59
    assert refused(lim).code == "rate_limited"
    clock.now += 1
    assert refused(lim) is None


def test_the_minute_window_slides_instead_of_resetting_all_at_once(clock):
    lim = limiter(clock)
    for _ in range(5):
        lim.hit("ask", "1.1.1.1")
    clock.now += 30
    for _ in range(5):
        lim.hit("ask", "1.1.1.1")
    clock.now += 30  # the first five are 60 s old, the second five are 30 s old
    for _ in range(5):
        assert refused(lim) is None
    assert refused(lim).code == "rate_limited"


def test_a_refused_request_does_not_use_up_the_window(clock):
    lim = limiter(clock)
    for _ in range(10):
        lim.hit("ask", "1.1.1.1")
    for _ in range(20):  # a client that keeps hammering
        assert refused(lim).code == "rate_limited"
    clock.now += 60
    assert refused(lim) is None


# --- per day ---


def spaced_asks(lim, clock, count, ip="1.1.1.1"):
    for _ in range(count):
        lim.hit("ask", ip)
        clock.now += 61  # stay under the per-minute limit


def test_the_sixtieth_ask_of_the_day_passes_and_the_sixty_first_is_rate_limited(clock):
    lim = limiter(clock)
    spaced_asks(lim, clock, 59)
    assert refused(lim) is None
    clock.now += 61
    error = refused(lim)
    assert (error.code, error.status) == ("rate_limited", 429)


def test_the_counter_resets_on_the_next_utc_day(clock):
    lim = limiter(clock, Rule(per_minute=10, per_day=2, global_per_day=None))
    lim.hit("ask", "1.1.1.1")
    lim.hit("ask", "1.1.1.1")
    assert refused(lim).code == "rate_limited"
    clock.now = 11 * DAY  # 00:00 UTC
    assert refused(lim) is None


def test_the_day_is_a_calendar_day_not_a_rolling_24_hours(clock):
    lim = limiter(clock, Rule(per_minute=10, per_day=1, global_per_day=None))
    clock.now = 11 * DAY - 1  # one second before midnight
    lim.hit("ask", "1.1.1.1")
    clock.now += 1
    assert refused(lim) is None


# --- two IPs, global cap ---


def test_two_ips_are_independent(clock):
    lim = limiter(clock)
    for _ in range(10):
        lim.hit("ask", "1.1.1.1")
    assert refused(lim, ip="1.1.1.1").code == "rate_limited"
    assert refused(lim, ip="2.2.2.2") is None


def test_the_five_hundredth_ask_passes_and_the_next_is_daily_cap_reached(clock):
    lim = limiter(clock)
    for number in range(500):
        assert refused(lim, ip=f"10.0.{number // 250}.{number % 250}") is None
    error = refused(lim, ip="9.9.9.9")
    assert (error.code, error.status) == ("daily_cap_reached", 503)
    assert "tomorrow" in error.message.lower()


def test_the_global_cap_resets_on_the_next_utc_day(clock):
    lim = limiter(clock, Rule(per_minute=10, per_day=60, global_per_day=1))
    lim.hit("ask", "1.1.1.1")
    assert refused(lim, ip="2.2.2.2").code == "daily_cap_reached"
    clock.now = 11 * DAY
    assert refused(lim, ip="2.2.2.2") is None


def test_a_request_refused_for_the_ip_limit_does_not_use_the_global_cap(clock):
    lim = limiter(clock, Rule(per_minute=1, per_day=60, global_per_day=2))
    lim.hit("ask", "1.1.1.1")
    for _ in range(5):
        assert refused(lim, ip="1.1.1.1").code == "rate_limited"
    assert refused(lim, ip="2.2.2.2") is None  # the second and last global slot is still free


def test_a_request_refused_for_the_global_cap_does_not_use_the_ip_quota(clock):
    lim = limiter(clock, Rule(per_minute=1, per_day=60, global_per_day=1))
    lim.hit("ask", "1.1.1.1")
    assert refused(lim, ip="2.2.2.2").code == "daily_cap_reached"
    clock.now = 11 * DAY
    assert refused(lim, ip="2.2.2.2") is None
    assert refused(lim, ip="2.2.2.2").code == "rate_limited"


def test_the_ip_limit_is_checked_before_the_global_cap(clock):
    lim = limiter(clock, Rule(per_minute=1, per_day=60, global_per_day=1))
    lim.hit("ask", "1.1.1.1")
    assert refused(lim, ip="1.1.1.1").code == "rate_limited"  # FR-ST-21: rate limit, then daily cap


def test_no_global_cap_means_unlimited(clock):
    lim = limiter(clock, Rule(per_minute=1000, per_day=100_000, global_per_day=None))
    for number in range(2000):
        assert refused(lim, ip=f"10.0.{number // 250}.{number % 250}") is None


# --- the other endpoints ---


def test_transcribe_is_ten_per_minute_sixty_per_day_global_500(clock):
    minute = build_limiter(get_settings(), clock)
    for _ in range(10):
        assert refused(minute, "transcribe") is None
    assert refused(minute, "transcribe").code == "rate_limited"

    day = build_limiter(get_settings(), clock)
    for _ in range(60):
        assert refused(day, "transcribe") is None
        clock.now += 61
    assert refused(day, "transcribe").code == "rate_limited"

    global_cap = build_limiter(get_settings(), clock)
    for number in range(500):
        assert refused(global_cap, "transcribe", ip=f"10.0.{number // 250}.{number % 250}") is None
    assert refused(global_cap, "transcribe", ip="9.9.9.9").code == "daily_cap_reached"


def test_speak_is_twenty_per_minute_120_per_day_and_has_no_global_cap(clock):
    minute = build_limiter(get_settings(), clock)
    for _ in range(20):
        assert refused(minute, "speak") is None
    assert refused(minute, "speak").code == "rate_limited"

    day = build_limiter(get_settings(), clock)
    for _ in range(120):
        assert refused(day, "speak") is None
        clock.now += 61
    assert refused(day, "speak").code == "rate_limited"
    for number in range(600):  # many IPs: only the per-IP limits apply
        assert refused(day, "speak", ip=f"10.1.{number // 250}.{number % 250}") is None


def test_endpoints_have_separate_quotas(clock):
    lim = build_limiter(get_settings(), clock)
    for _ in range(10):
        lim.hit("ask", "1.1.1.1")
    assert refused(lim, "ask").code == "rate_limited"
    assert refused(lim, "transcribe") is None
    assert refused(lim, "speak") is None


# --- config ---


@pytest.mark.parametrize(
    "variable,endpoint",
    [("ASK_PER_MINUTE", "ask"), ("TRANSCRIBE_PER_MINUTE", "transcribe"), ("SPEAK_PER_MINUTE", "speak")],
)
def test_a_non_default_per_minute_value_shifts_the_boundary(monkeypatch, clock, variable, endpoint):
    monkeypatch.setenv(variable, "3")
    lim = build_limiter(get_settings(), clock)
    for _ in range(3):
        assert refused(lim, endpoint) is None
    assert refused(lim, endpoint).code == "rate_limited"


@pytest.mark.parametrize(
    "variable,endpoint",
    [("ASK_PER_DAY", "ask"), ("TRANSCRIBE_PER_DAY", "transcribe"), ("SPEAK_PER_DAY", "speak")],
)
def test_a_non_default_per_day_value_shifts_the_boundary(monkeypatch, clock, variable, endpoint):
    monkeypatch.setenv(variable, "4")
    lim = build_limiter(get_settings(), clock)
    for _ in range(4):
        lim.hit(endpoint, "1.1.1.1")
        clock.now += 61
    assert refused(lim, endpoint).code == "rate_limited"


@pytest.mark.parametrize("variable,endpoint", [("ASK_GLOBAL_PER_DAY", "ask"), ("TRANSCRIBE_GLOBAL_PER_DAY", "transcribe")])
def test_a_non_default_global_cap_shifts_the_boundary(monkeypatch, clock, variable, endpoint):
    monkeypatch.setenv(variable, "3")
    lim = build_limiter(get_settings(), clock)
    for number in range(3):
        assert refused(lim, endpoint, ip=f"2.2.2.{number}") is None
    assert refused(lim, endpoint, ip="2.2.2.9").code == "daily_cap_reached"


# --- Retry-After ---


def test_a_minute_refusal_says_when_the_oldest_request_leaves_the_window(clock):
    lim = limiter(clock)
    for _ in range(10):
        lim.hit("ask", "1.1.1.1")
        clock.now += 1
    # the first request was 10 s ago, so it leaves the window in 50 s
    assert refused(lim).headers == {"Retry-After": "50"}


def test_a_daily_refusal_says_how_long_until_midnight_utc(clock):
    lim = limiter(clock, Rule(per_minute=10, per_day=1, global_per_day=1))
    lim.hit("ask", "1.1.1.1")
    until_midnight = str(DAY - 3600)
    assert refused(lim).headers == {"Retry-After": until_midnight}  # per-IP day limit
    assert refused(lim, ip="2.2.2.2").headers == {"Retry-After": until_midnight}  # global cap


# --- memory ---


def test_a_new_utc_day_drops_every_counter_so_memory_stays_bounded(clock):
    lim = limiter(clock, Rule(per_minute=10, per_day=60, global_per_day=None))
    for number in range(1000):
        lim.hit("ask", f"10.0.{number // 250}.{number % 250}")
    assert lim.tracked_ips() == 1000
    clock.now = 11 * DAY
    lim.hit("ask", "1.1.1.1")
    assert lim.tracked_ips() == 1


def test_refused_requests_leave_no_state_behind(clock):
    lim = limiter(clock, Rule(per_minute=10, per_day=60, global_per_day=1))
    lim.hit("ask", "1.1.1.1")
    for number in range(100):  # the global cap is used up, so every new IP is refused
        assert refused(lim, ip=f"10.0.0.{number}").code == "daily_cap_reached"
    assert lim.tracked_ips() == 1
    assert len(lim.recent) == 1


# --- client ip ---


class FakeRequest:
    def __init__(self, headers=None, host="9.9.9.9"):
        self.headers = headers or {}
        self.client = None if host is None else type("Client", (), {"host": host})()


def test_no_forwarded_header_uses_the_socket_address():
    assert client_ip(FakeRequest()) == "9.9.9.9"


def test_a_single_forwarded_entry_is_the_client():
    assert client_ip(FakeRequest({"x-forwarded-for": "203.0.113.7"})) == "203.0.113.7"


def test_with_several_forwarded_entries_the_last_is_used_because_earlier_ones_can_be_forged():
    request = FakeRequest({"x-forwarded-for": "1.2.3.4, 5.6.7.8, 203.0.113.7"})
    assert client_ip(request) == "203.0.113.7"


def test_whitespace_around_forwarded_entries_is_ignored():
    assert client_ip(FakeRequest({"x-forwarded-for": "1.2.3.4 ,  203.0.113.7  "})) == "203.0.113.7"


def test_an_empty_forwarded_header_falls_back_to_the_socket_address():
    assert client_ip(FakeRequest({"x-forwarded-for": " "})) == "9.9.9.9"


def test_no_header_and_no_socket_address_gives_a_placeholder():
    assert client_ip(FakeRequest(host=None)) == "unknown"
