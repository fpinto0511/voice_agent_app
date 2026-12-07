"""POST /api/ask as server-sent events, contract B (FR-ST-20..25, FR-ST-28, NFR-ST-2)."""

import asyncio
import json
import threading
import time
from contextlib import contextmanager

import duckdb
import httpx
import pytest
import uvicorn
from fastapi.testclient import TestClient

from app.agent.provider import LLMUnavailable
from app.deps import get_db, get_llm
from app.main import create_app
from app.routes.ask import event_stream
from tests.fakes import FakeLLM, tool_reply

SQL = "SELECT name, founded FROM clubs ORDER BY founded"
BAR = {"type": "bar", "x": "name", "y": ["founded"], "title": "Founding year"}
SSE = {"Accept": "text/event-stream"}
STAGES = {"thinking", "reading_schema", "running_query", "retrying_query", "writing_answer"}


def answered():
    return [
        tool_reply("list_tables"),
        tool_reply("run_sql", query=SQL),
        tool_reply("final_answer", status="answered", answer="Ajax is the oldest.", chart_spec=BAR),
    ]


def parse_sse(text: str) -> list[tuple[str, dict]]:
    """The wire format is `event: <name>\\ndata: <json>\\n\\n`; anything else fails here."""
    events = []
    for block in text.split("\n\n")[:-1]:
        event_line, data_line = block.split("\n")
        assert event_line.startswith("event: ") and data_line.startswith("data: ")
        events.append((event_line.removeprefix("event: "), json.loads(data_line.removeprefix("data: "))))
    return events


@pytest.fixture
def db():
    conn = duckdb.connect()
    conn.execute("CREATE TABLE clubs (name VARCHAR, founded INTEGER)")
    conn.execute("INSERT INTO clubs VALUES ('Ajax', 1900), ('Benfica', 1904)")
    yield conn
    conn.close()


def make_app(db, llm):
    app = create_app()  # no `with`: startup is skipped, so the overrides are the only wiring
    app.dependency_overrides[get_db] = lambda: db
    app.dependency_overrides[get_llm] = lambda: llm
    return app


def stream(client, question="Which club is oldest?"):
    return client.post("/api/ask", json={"question": question}, headers=SSE)


class BlockingLLM(FakeLLM):
    """A FakeLLM whose every call waits for `release`, so a test can act while a call is in flight."""

    def __init__(self, script):
        super().__init__(script)
        self.release = threading.Event()

    def generate(self, messages, tools):
        self.release.wait(timeout=10)
        return super().generate(messages, tools)


@contextmanager
def live_server(app):
    """A real server on a free port: TestClient hands the body over only when the response is complete."""
    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=0, log_level="warning", lifespan="off"))
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    deadline = time.monotonic() + 5
    while not server.started:
        assert time.monotonic() < deadline, "the test server did not start"
        time.sleep(0.01)
    port = server.servers[0].sockets[0].getsockname()[1]
    try:
        yield f"http://127.0.0.1:{port}"
    finally:
        server.should_exit = True
        server.force_exit = True  # do not wait for open connections: no thread or port may outlive the test
        thread.join(timeout=5)


def open_stream(base):
    return httpx.stream("POST", f"{base}/api/ask", json={"question": "Q"}, headers=SSE)


def test_a_normal_run_sends_progress_events_then_exactly_one_result(db):
    response = stream(TestClient(make_app(db, FakeLLM(answered()))))
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/event-stream")
    events = parse_sse(response.text)
    names = [name for name, _ in events]
    assert names[-1] == "result"
    assert set(names[:-1]) == {"progress"}
    assert len(names) > 1
    assert all(data["stage"] in STAGES for name, data in events if name == "progress")


def test_decimals_and_dates_in_the_rows_reach_the_result_as_in_the_json_response(db):
    sql = (
        "SELECT name, 12.50::DECIMAL(10,2) AS fee, 7::DECIMAL(38,0) AS total, "
        "DATE '2020-01-02' AS day, TIMESTAMP '2020-01-02 03:04:05' AS moment FROM clubs LIMIT 1"
    )
    script = [
        tool_reply("run_sql", query=sql),
        tool_reply("final_answer", status="answered", answer="Ajax.", chart_spec={"type": "table"}),
    ]
    events = parse_sse(stream(TestClient(make_app(db, FakeLLM(script)))).text)
    name, data = events[-1]
    assert name == "result"
    assert data["rows"] == [
        {"name": "Ajax", "fee": 12.5, "total": 7, "day": "2020-01-02", "moment": "2020-01-02T03:04:05"}
    ]


def test_the_stream_is_not_buffered_by_caches_or_proxies(db):
    response = stream(TestClient(make_app(db, FakeLLM(answered()))))
    assert response.headers["cache-control"] == "no-cache"
    assert response.headers["x-accel-buffering"] == "no"


def test_the_first_event_arrives_before_the_llm_replies(db):
    llm = BlockingLLM(answered())  # blocked: the first reply cannot exist yet
    try:
        with live_server(make_app(db, llm)) as base, open_stream(base) as response:
            lines = response.iter_lines()
            assert next(lines) == "event: progress"
            assert json.loads(next(lines).removeprefix("data: ")) == {"stage": "thinking", "step": 1}
            assert llm.calls == 0
    finally:
        llm.release.set()  # never leave the worker thread waiting


@pytest.mark.parametrize("question", ["x" * 301, "   "])
def test_an_invalid_question_is_a_plain_json_error_and_no_stream(db, question):
    llm = FakeLLM(answered())
    response = stream(TestClient(make_app(db, llm)), question)
    assert response.status_code == 422
    assert response.headers["content-type"].startswith("application/json")
    assert response.json()["error"]["code"] == "invalid_input"
    assert llm.calls == 0


def test_over_the_rate_limit_is_a_plain_429_and_no_stream(db, monkeypatch):
    monkeypatch.setenv("ASK_PER_MINUTE", "1")
    client = TestClient(make_app(db, FakeLLM(answered() * 2)))
    assert stream(client).status_code == 200
    response = stream(client)
    assert response.status_code == 429
    assert response.headers["content-type"].startswith("application/json")
    assert response.json()["error"]["code"] == "rate_limited"


def test_over_the_daily_cap_is_a_plain_503_and_no_stream(db, monkeypatch):
    monkeypatch.setenv("ASK_GLOBAL_PER_DAY", "1")
    client = TestClient(make_app(db, FakeLLM(answered() * 2)))
    assert stream(client).status_code == 200
    response = stream(client)
    assert response.status_code == 503
    assert response.headers["content-type"].startswith("application/json")
    assert response.json()["error"]["code"] == "daily_cap_reached"


def test_an_llm_failure_mid_stream_is_an_error_event_on_a_200_response(db):
    class FailsOnSecondCall:
        calls = 0

        def generate(self, messages, tools):
            self.calls += 1
            if self.calls == 2:
                raise LLMUnavailable("Gemini returned HTTP 500")
            return tool_reply("list_tables")

    response = stream(TestClient(make_app(db, FailsOnSecondCall())))
    assert response.status_code == 200
    events = parse_sse(response.text)
    assert [name for name, _ in events].count("error") == 1
    assert events[-1][0] == "error"
    assert events[-1][1]["code"] == "llm_unavailable"
    assert events[-1][1]["message"]
    assert "result" not in [name for name, _ in events]


def test_an_unexpected_failure_still_ends_with_one_error_event(db, monkeypatch):
    def explode(*args, **kwargs):
        raise RuntimeError("secret internal detail")

    monkeypatch.setattr("app.routes.ask.run_agent", explode)
    response = stream(TestClient(make_app(db, FakeLLM([]))))
    events = parse_sse(response.text)
    assert [name for name, _ in events] == ["error"]
    assert "secret internal detail" not in response.text


def test_without_the_accept_header_the_json_form_is_unchanged(db):
    client = TestClient(make_app(db, FakeLLM(answered())))
    response = client.post("/api/ask", json={"question": "Which club is oldest?"})
    assert response.headers["content-type"] == "application/json"
    assert set(response.json()) == {"status", "answer", "sql", "rows", "truncated", "chart_spec"}


def test_both_forms_return_the_same_payload_apart_from_timings(db):
    plain = TestClient(make_app(db, FakeLLM(answered()))).post("/api/ask", json={"question": "Q"}).json()
    streamed = parse_sse(stream(TestClient(make_app(db, FakeLLM(answered())))).text)[-1][1]
    timings = streamed.pop("timings")
    assert streamed == plain
    assert set(timings) == {"llm_ms", "sql_ms", "total_ms"}


def test_timings_are_integers_and_the_total_covers_llm_and_sql(db):
    class SlowLLM(FakeLLM):
        def generate(self, messages, tools):
            time.sleep(0.02)
            return super().generate(messages, tools)

    result = parse_sse(stream(TestClient(make_app(db, SlowLLM(answered())))).text)[-1][1]
    timings = result["timings"]
    assert all(type(value) is int for value in timings.values())
    assert timings["llm_ms"] >= 40  # three calls of 20 ms, with timer slack
    assert timings["total_ms"] >= timings["llm_ms"] + timings["sql_ms"]


def test_step_numbers_in_progress_events_never_decrease(db):
    script = [tool_reply("run_sql", query="SELECT nope FROM clubs"), *answered()]
    events = parse_sse(stream(TestClient(make_app(db, FakeLLM(script)))).text)
    steps = [data["step"] for name, data in events if name == "progress"]
    assert steps == sorted(steps)
    assert steps[0] == 1
    assert steps[-1] > 1


def test_one_stream_counts_as_one_ask_for_the_limits(db):
    app = make_app(db, FakeLLM(answered()))
    stream(TestClient(app))
    assert sum(app.state.limiter.today.values()) == 1


def test_after_the_stream_is_closed_the_llm_is_not_called_again_and_the_ask_is_logged_as_disconnected(db, caplog):
    """Closing the generator is what Starlette does when the client disconnects."""
    llm = BlockingLLM([tool_reply("list_tables")] * 6)

    async def disconnect_midway():
        stream = event_stream("Q", llm, db, "", time.monotonic())
        assert "thinking" in await anext(stream)  # the loop is now waiting inside the first LLM call
        await stream.aclose()
        llm.release.set()  # the one in-flight call finishes; the loop must not start another
        deadline = time.monotonic() + 5
        while not ask_lines() and time.monotonic() < deadline:
            await asyncio.sleep(0.01)  # the worker thread logs when it stops

    def ask_lines():
        return [json.loads(r.getMessage()) for r in caplog.records if r.name == "app.routes.ask"]

    with caplog.at_level("INFO", logger="app.routes.ask"):
        asyncio.run(disconnect_midway())
    assert llm.calls == 1
    assert [line["status"] for line in ask_lines()] == ["client_disconnected"]
