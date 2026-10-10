import pytest
from fastapi.testclient import TestClient

from app.main import create_app
from app.settings import get_settings

ORIGIN = "https://a.app"


def make_client(monkeypatch, origins: str | None) -> TestClient:
    if origins is None:
        monkeypatch.delenv("ALLOWED_ORIGINS", raising=False)
    else:
        monkeypatch.setenv("ALLOWED_ORIGINS", origins)
    get_settings.cache_clear()
    return TestClient(create_app())


@pytest.fixture(autouse=True)
def reset_settings():
    yield
    get_settings.cache_clear()


def test_allowed_origin_gets_header_and_other_origin_does_not(monkeypatch):
    client = make_client(monkeypatch, ORIGIN)
    ok = client.get("/health", headers={"Origin": ORIGIN})
    other = client.get("/health", headers={"Origin": "https://evil.app"})
    assert ok.headers["access-control-allow-origin"] == ORIGIN
    assert "access-control-allow-origin" not in other.headers


def test_preflight_from_allowed_origin_succeeds(monkeypatch):
    client = make_client(monkeypatch, ORIGIN)
    r = client.options(
        "/health",
        headers={"Origin": ORIGIN, "Access-Control-Request-Method": "POST"},
    )
    assert r.status_code == 200
    assert r.headers["access-control-allow-origin"] == ORIGIN


def test_server_timing_is_exposed(monkeypatch):
    client = make_client(monkeypatch, ORIGIN)
    r = client.get("/health", headers={"Origin": ORIGIN})
    assert "Server-Timing" in r.headers["access-control-expose-headers"]


@pytest.mark.parametrize("origins", [None, ""])
def test_empty_allowlist_allows_no_origin(monkeypatch, origins):
    client = make_client(monkeypatch, origins)
    r = client.get("/health", headers={"Origin": ORIGIN})
    assert "access-control-allow-origin" not in r.headers
