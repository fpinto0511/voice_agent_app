"""The limiter as seen through POST /api/ask (FR-BE-50, FR-BE-51, FR-BE-52, FR-ST-21)."""

import duckdb
import pytest
from fastapi.testclient import TestClient

from app.deps import get_db, get_llm
from app.limits import Limiter, build_limiter
from app.main import create_app
from app.settings import get_settings
from tests.fakes import FakeLLM, tool_reply

ORIGIN = "https://a.app"
DAY = 86_400


class Clock:
    def __init__(self, now=10 * DAY + 3600):
        self.now = now

    def __call__(self):
        return self.now


def declining_llm(asks=100):
    return FakeLLM([tool_reply("final_answer", status="off_topic", answer="Football data only.")] * asks)


def make_client(llm=None, clock=None, headers=None) -> TestClient:
    app = create_app()
    app.dependency_overrides[get_db] = lambda: duckdb.connect()
    app.dependency_overrides[get_llm] = lambda: llm or declining_llm()
    if clock is not None:
        app.state.limiter = build_limiter(get_settings(), clock)
    return TestClient(app, headers=headers)


def ask(client, question="Which club is oldest?", **kwargs):
    return client.post("/api/ask", json={"question": question}, **kwargs)


def test_the_app_builds_its_limiter_without_a_startup_hook():
    # Tests (and the real app) get one limiter per app; routes reach it through a dependency.
    assert isinstance(create_app().state.limiter, Limiter)


def test_ten_asks_pass_and_the_eleventh_is_429_rate_limited_in_the_error_shape():
    client = make_client(clock=Clock())
    for _ in range(10):
        assert ask(client).status_code == 200
    response = ask(client)
    assert response.status_code == 429
    body = response.json()
    assert set(body) == {"error"}
    assert body["error"]["code"] == "rate_limited"
    assert body["error"]["message"]
    assert response.headers["retry-after"] == "60"


def test_a_refused_ask_never_reaches_the_llm():
    llm = declining_llm()
    client = make_client(llm, clock=Clock())
    for _ in range(10):
        ask(client)
    assert ask(client).status_code == 429
    assert llm.calls == 10


def test_the_window_frees_after_sixty_seconds():
    clock = Clock()
    client = make_client(clock=clock)
    for _ in range(10):
        ask(client)
    assert ask(client).status_code == 429
    clock.now += 60
    assert ask(client).status_code == 200


def test_the_global_daily_cap_is_503_daily_cap_reached_with_a_friendly_message(monkeypatch):
    monkeypatch.setenv("ASK_GLOBAL_PER_DAY", "1")
    client = make_client(clock=Clock())
    assert ask(client, headers={"X-Forwarded-For": "1.1.1.1"}).status_code == 200
    response = ask(client, headers={"X-Forwarded-For": "2.2.2.2"})
    assert response.status_code == 503
    assert response.json()["error"]["code"] == "daily_cap_reached"
    assert "tomorrow" in response.json()["error"]["message"].lower()
    assert int(response.headers["retry-after"]) == DAY - 3600


def test_a_non_default_limit_from_the_environment_reaches_the_endpoint(monkeypatch):
    monkeypatch.setenv("ASK_PER_MINUTE", "2")
    client = make_client(clock=Clock())
    assert [ask(client).status_code for _ in range(3)] == [200, 200, 429]


# --- what does not count ---


def test_requests_that_fail_validation_do_not_use_quota(monkeypatch):
    monkeypatch.setenv("ASK_PER_MINUTE", "1")
    client = make_client(clock=Clock())
    assert ask(client, "x" * 301).status_code == 422
    assert ask(client, "   ").status_code == 422
    assert client.post("/api/ask").status_code == 422  # no body
    assert client.post("/api/ask", json={"question": 5}).status_code == 422
    assert ask(client).status_code == 200  # the one allowed ask is still free
    assert ask(client).status_code == 429


def test_the_length_check_comes_before_the_rate_limit():
    client = make_client(clock=Clock())
    for _ in range(10):
        ask(client)
    assert ask(client).status_code == 429
    assert ask(client, "x" * 301).status_code == 422  # FR-ST-21: length, then rate limit


def test_a_hundred_health_checks_use_no_quota():
    client = make_client(clock=Clock())
    for _ in range(100):
        assert client.get("/health").status_code == 200
    assert [ask(client).status_code for _ in range(10)] == [200] * 10


def test_a_preflight_options_request_is_not_counted(monkeypatch):
    monkeypatch.setenv("ALLOWED_ORIGINS", ORIGIN)
    monkeypatch.setenv("ASK_PER_MINUTE", "1")
    client = make_client(clock=Clock())
    preflight = {"Origin": ORIGIN, "Access-Control-Request-Method": "POST"}
    for _ in range(20):
        assert client.options("/api/ask", headers=preflight).status_code == 200
    assert ask(client, headers={"Origin": ORIGIN}).status_code == 200


# --- which client is limited ---


def test_without_a_forwarded_header_the_socket_address_is_the_client():
    client = make_client(clock=Clock())
    for _ in range(10):
        ask(client)
    assert ask(client).status_code == 429  # every request came from the test client's one address


def test_two_forwarded_addresses_are_limited_separately():
    client = make_client(clock=Clock())
    for _ in range(10):
        assert ask(client, headers={"X-Forwarded-For": "1.1.1.1"}).status_code == 200
    assert ask(client, headers={"X-Forwarded-For": "1.1.1.1"}).status_code == 429
    assert ask(client, headers={"X-Forwarded-For": "2.2.2.2"}).status_code == 200


def test_a_forged_first_entry_does_not_dodge_the_limit():
    client = make_client(clock=Clock())
    for number in range(10):
        ask(client, headers={"X-Forwarded-For": f"6.6.6.{number}, 1.1.1.1"})  # a new fake address each time
    assert ask(client, headers={"X-Forwarded-For": "7.7.7.7, 1.1.1.1"}).status_code == 429


@pytest.mark.parametrize("secret", ["fake-key-for-the-limit-test"])
def test_the_error_body_carries_no_internal_detail(secret, monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", secret)
    monkeypatch.setenv("ASK_PER_MINUTE", "1")
    client = make_client(clock=Clock())
    ask(client)
    refused = ask(client)
    assert refused.status_code == 429
    assert secret not in refused.text
    assert set(refused.json()["error"]) == {"code", "message"}
