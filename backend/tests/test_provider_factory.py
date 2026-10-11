import dataclasses

import duckdb
import httpx
import pytest

from app.agent.loop import run_agent
from app.agent.providers.factory import get_provider
from app.agent.providers.gemini import GeminiProvider
from app.db import new_cursor, open_database
from app.settings import get_settings
from tests.fakes import FakeLLM, tool_reply


def settings_with(monkeypatch, **env):
    for name, value in {"GEMINI_API_KEY": "fake-key", **env}.items():
        monkeypatch.setenv(name, value)
    get_settings.cache_clear()
    return get_settings()


def test_unknown_provider_is_a_clear_error(monkeypatch):
    with pytest.raises(ValueError, match="LLM_PROVIDER 'nope'.*gemini"):
        get_provider(settings_with(monkeypatch, LLM_PROVIDER="nope"))


def test_gemini_needs_a_key(monkeypatch):
    with pytest.raises(ValueError, match="GEMINI_API_KEY"):
        get_provider(settings_with(monkeypatch, GEMINI_API_KEY=""))


def test_gemini_is_built_from_the_settings(monkeypatch):
    settings = settings_with(
        monkeypatch,
        GEMINI_MODEL="some-model",
        GEMINI_FALLBACK_MODEL="some-fallback",
        GEMINI_PRIMARY_COOLDOWN_SECONDS="30",
        LLM_TIMEOUT_SECONDS="7",
    )
    provider = get_provider(settings)

    assert isinstance(provider, GeminiProvider)
    assert provider.model == "some-model"
    assert provider.fallback_model == "some-fallback"
    assert provider.primary_cooldown == 30
    assert provider.temperature == 0
    assert provider.client.timeout == httpx.Timeout(7)


def gemini_call(name: str, **args) -> dict:
    return {"candidates": [{"content": {"parts": [{"functionCall": {"name": name, "args": args}}]}}]}


@pytest.fixture
def cursor(tmp_path):
    path = tmp_path / "small.duckdb"
    setup = duckdb.connect(str(path))
    setup.execute("CREATE TABLE clubs (name VARCHAR, founded INTEGER)")
    setup.execute("INSERT INTO clubs VALUES ('Ajax', 1900), ('Benfica', 1904)")
    setup.close()
    db = open_database(path)
    yield new_cursor(db)
    db.close()


SQL = "SELECT name FROM clubs ORDER BY founded"
QUESTION = "Which club is the oldest?"


def test_the_loop_gives_the_same_result_with_fake_llm_and_with_gemini_from_the_factory(monkeypatch, cursor):
    """NFR-BE-15: the loop does not know which provider it talks to."""
    fake = FakeLLM([tool_reply("run_sql", query=SQL), tool_reply("final_answer", status="answered", answer="Ajax.")])
    scripted = iter([gemini_call("run_sql", query=SQL), gemini_call("final_answer", status="answered", answer="Ajax.")])
    gemini = get_provider(
        settings_with(monkeypatch),
        transport=httpx.MockTransport(lambda request: httpx.Response(200, json=next(scripted))),
    )

    expected = run_agent(QUESTION, fake, cursor)
    actual = run_agent(QUESTION, gemini, cursor)

    def without_timings(result):
        fields = dataclasses.asdict(result)  # wall-clock times differ between two runs
        fields.pop("llm_ms"), fields.pop("sql_ms")
        fields["trace"] = [{k: v for k, v in step.items() if k not in ("llm_ms", "tool_ms")} for step in fields["trace"]]
        return fields

    assert without_timings(actual) == without_timings(expected)
    assert actual.status == "answered" and actual.rows == [("Ajax",), ("Benfica",)]
