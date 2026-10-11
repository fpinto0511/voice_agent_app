import json
import logging

import duckdb
import httpx
import pytest
from fastapi.testclient import TestClient

from app.agent.provider import LLMUnavailable
from app.agent.providers.factory import get_provider
from app.agent.providers.gemini import GeminiProvider
from app.deps import get_db, get_llm
from app.main import create_app
from app.settings import get_settings
from tests.fakes import FakeLLM, tool_reply

SQL = "SELECT name, founded FROM clubs ORDER BY founded"
BAR = {"type": "bar", "x": "name", "y": ["founded"], "title": "Founding year"}
ANSWER = "Ajax is the oldest."
CONTRACT_KEYS = {"status", "answer", "sql", "rows", "truncated", "chart_spec"}
LOG_FIELDS = {
    "status", "llm_ms", "sql_ms", "total_ms", "steps", "failed_sql",
    "input_tokens", "output_tokens", "validation_blocked", "validation_rescued", "literal_refused",
}  # fmt: skip


def answered(chart_spec=BAR, sql=SQL, answer=ANSWER, **tokens):
    return [
        tool_reply("run_sql", query=sql, **tokens),
        tool_reply("final_answer", status="answered", answer=answer, chart_spec=chart_spec, **tokens),
    ]


def declined(status):
    return [tool_reply("final_answer", status=status, answer="Football data only.")]


class RaisingLLM:
    def generate(self, messages, tools):
        raise LLMUnavailable("Gemini returned HTTP 500")


@pytest.fixture
def db():
    conn = duckdb.connect()
    conn.execute("CREATE TABLE clubs (name VARCHAR, founded INTEGER)")
    conn.execute("INSERT INTO clubs VALUES ('Ajax', 1900), ('Benfica', 1904)")
    yield conn
    conn.close()


@pytest.fixture
def small_db_file(tmp_path):
    path = tmp_path / "small.duckdb"
    setup = duckdb.connect(str(path))
    setup.execute("CREATE TABLE clubs (name VARCHAR, founded INTEGER)")
    setup.execute("INSERT INTO clubs VALUES ('Ajax', 1900), ('Benfica', 1904)")
    setup.close()
    return path


def make_client(db, llm) -> TestClient:
    # No `with`: startup is skipped, so the overrides below are the only wiring.
    app = create_app()
    app.dependency_overrides[get_db] = lambda: db
    app.dependency_overrides[get_llm] = lambda: llm
    return TestClient(app)


def ask(client, question="Which club is oldest?"):
    return client.post("/api/ask", json={"question": question})


def ask_records(caplog):
    return [r for r in caplog.records if r.name == "app.routes.ask"]


# --- contract A ---


@pytest.mark.parametrize("script", [answered(), declined("no_answer"), declined("off_topic")])
def test_the_response_keys_equal_the_contract_keys_exactly(db, script):
    response = ask(make_client(db, FakeLLM(script)))
    assert response.status_code == 200
    assert set(response.json()) == CONTRACT_KEYS


def test_an_answered_ask_returns_the_answer_the_sql_and_the_rows_as_objects(db):
    body = ask(make_client(db, FakeLLM(answered()))).json()
    assert body == {
        "status": "answered",
        "answer": ANSWER,
        "sql": SQL,
        "rows": [{"name": "Ajax", "founded": 1900}, {"name": "Benfica", "founded": 1904}],
        "truncated": False,
        "chart_spec": BAR,
    }


@pytest.mark.parametrize("status", ["no_answer", "off_topic"])
def test_a_declined_ask_has_no_sql_no_rows_and_a_table_chart(db, status):
    body = ask(make_client(db, FakeLLM(declined(status)))).json()
    assert body == {
        "status": status,
        "answer": "Football data only.",
        "sql": None,
        "rows": [],
        "truncated": False,
        "chart_spec": {"type": "table"},
    }


def test_the_question_reaches_the_agent_without_surrounding_whitespace(db):
    llm = FakeLLM(declined("off_topic"))
    ask(make_client(db, llm), "  Which club is oldest?\n")
    assert llm.received[0][-1] == {"role": "user", "content": "Which club is oldest?"}


def test_the_agent_gets_the_system_prompt(db):
    llm = FakeLLM(declined("off_topic"))
    ask(make_client(db, llm))
    first = llm.received[0][0]
    assert first["role"] == "system" and "football data analyst" in first["content"]


# --- input checks (FR-BE-52) ---


def test_a_question_of_300_characters_is_accepted(db):
    assert ask(make_client(db, FakeLLM(declined("off_topic"))), "q" * 300).status_code == 200


def test_a_question_of_301_characters_is_invalid_input_and_never_reaches_the_llm(db):
    llm = FakeLLM([])
    response = ask(make_client(db, llm), "q" * 301)
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "invalid_input"
    assert llm.calls == 0


@pytest.mark.parametrize("question", ["", "   ", "\n\t "])
def test_an_empty_or_whitespace_only_question_is_invalid_input(db, question):
    llm = FakeLLM([])
    response = ask(make_client(db, llm), question)
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "invalid_input"
    assert llm.calls == 0


def test_padding_does_not_count_towards_the_300_characters(db):
    padded = "  " + "q" * 300 + "  "
    assert ask(make_client(db, FakeLLM(declined("off_topic"))), padded).status_code == 200


@pytest.mark.parametrize("request_kwargs", [{}, {"json": {}}, {"json": {"question": 5}}, {"content": "not json"}])
def test_a_missing_or_malformed_body_is_invalid_input_in_the_error_shape(db, request_kwargs):
    response = make_client(db, FakeLLM([])).post("/api/ask", **request_kwargs)
    assert response.status_code == 422
    body = response.json()
    assert body["error"]["code"] == "invalid_input"
    assert "detail" not in body


# --- failures and result limits ---


def test_an_unavailable_llm_is_a_502_llm_unavailable(db):
    response = ask(make_client(db, RaisingLLM()))
    assert response.status_code == 502
    error = response.json()["error"]
    assert error["code"] == "llm_unavailable"
    assert "HTTP 500" not in error["message"]  # the provider's detail is for the log, not the user


def test_a_result_over_1000_rows_is_cut_and_marked_truncated(db):
    many = "SELECT c.name, r.range AS n FROM clubs c, range(1000) r"  # 2 clubs x 1000 = 2000 rows
    script = answered(chart_spec={"type": "table"}, sql=many, answer="Many rows.")
    body = ask(make_client(db, FakeLLM(script))).json()
    assert body["truncated"] is True
    assert len(body["rows"]) == 1000


def test_an_answer_backed_only_by_a_literal_query_never_reaches_the_response(db):
    literal = tool_reply("run_sql", query="SELECT 21.70 AS draw_percentage")
    claim = tool_reply("final_answer", status="answered", answer="21.7 percent were draws.", chart_spec={"type": "table"})
    body = ask(make_client(db, FakeLLM([literal, claim, *answered()]))).json()
    assert body["sql"] == SQL
    assert body["rows"] == [{"name": "Ajax", "founded": 1900}, {"name": "Benfica", "founded": 1904}]


def test_an_invalid_chart_spec_from_the_model_comes_back_as_a_table(db):
    body = ask(make_client(db, FakeLLM(answered(chart_spec={"type": "pie", "x": "name"})))).json()
    assert body["chart_spec"] == {"type": "table"}
    assert body["rows"] == [{"name": "Ajax", "founded": 1900}, {"name": "Benfica", "founded": 1904}]


def test_a_chart_spec_naming_a_column_the_query_did_not_return_comes_back_as_a_table(db):
    bad = {"type": "bar", "x": "name", "y": ["goals"], "title": "Goals"}
    assert ask(make_client(db, FakeLLM(answered(chart_spec=bad)))).json()["chart_spec"] == {"type": "table"}


def test_a_missing_chart_spec_comes_back_as_a_table(db):
    script = [answered()[0], tool_reply("final_answer", status="answered", answer=ANSWER)]
    assert ask(make_client(db, FakeLLM(script))).json()["chart_spec"] == {"type": "table"}


# --- real data (FR-BE-18) ---


@pytest.mark.data
def test_rows_equal_what_duckdb_returns_for_the_executed_sql(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "test-key")  # startup builds the provider; no call is made
    sql = "SELECT competition_id, name FROM competitions ORDER BY competition_id LIMIT 3"
    script = answered(chart_spec={"type": "table"}, sql=sql, answer="These are the first 3 competitions.")
    app = create_app()
    with TestClient(app) as client:
        app.dependency_overrides[get_llm] = lambda: FakeLLM(script)
        body = ask(client).json()
        expected = app.state.db.cursor().execute(body["sql"]).fetchall()
    assert body["sql"] == sql
    assert len(expected) == 3
    assert body["rows"] == [{"competition_id": id_, "name": name} for id_, name in expected]


# --- the log line (NFR-BE-11) ---


def test_one_log_line_per_ask_with_the_required_fields(db, caplog):
    llm = FakeLLM(answered(input_tokens=10, output_tokens=4))
    with caplog.at_level(logging.INFO, logger="app.routes.ask"):
        ask(make_client(db, llm))
    (record,) = ask_records(caplog)
    line = json.loads(record.getMessage())
    assert LOG_FIELDS <= set(line)
    assert line["status"] == "answered"
    assert (line["steps"], line["failed_sql"]) == (2, 0)
    assert (line["input_tokens"], line["output_tokens"]) == (20, 8)
    assert (line["validation_blocked"], line["validation_rescued"]) == (0, 0)
    assert line["total_ms"] >= line["llm_ms"] + line["sql_ms"] - 2  # each field is rounded on its own


def test_the_log_line_counts_failed_sql_and_validation(db, caplog):
    script = [
        tool_reply("run_sql", query="SELECT nope FROM clubs"),
        tool_reply("run_sql", query=SQL),
        tool_reply("final_answer", status="answered", answer="Ajax won 77 titles.", chart_spec=BAR),
        tool_reply("final_answer", status="answered", answer=ANSWER, chart_spec=BAR),
    ]
    with caplog.at_level(logging.INFO, logger="app.routes.ask"):
        ask(make_client(db, FakeLLM(script)))
    line = json.loads(ask_records(caplog)[0].getMessage())
    assert (line["failed_sql"], line["validation_blocked"], line["validation_rescued"]) == (1, 1, 1)


def test_the_log_line_counts_literal_refusals(db, caplog):
    literal = tool_reply("run_sql", query="SELECT 21.70 AS draw_percentage")
    claim = tool_reply("final_answer", status="answered", answer="21.7 percent were draws.", chart_spec={"type": "table"})
    with caplog.at_level(logging.INFO, logger="app.routes.ask"):
        ask(make_client(db, FakeLLM([literal, claim, *answered()])))
    line = json.loads(ask_records(caplog)[0].getMessage())
    assert (line["literal_refused"], line["validation_blocked"]) == (1, 0)


def test_the_log_line_says_why_a_chart_was_replaced(db, caplog):
    with caplog.at_level(logging.INFO, logger="app.routes.ask"):
        ask(make_client(db, FakeLLM(answered(chart_spec={"type": "pie"}))))
    (record,) = ask_records(caplog)  # still one line per ask
    assert json.loads(record.getMessage())["chart_fallback"] == "unknown chart type"


def test_an_unavailable_llm_still_logs_one_line(db, caplog):
    with caplog.at_level(logging.INFO, logger="app.routes.ask"):
        ask(make_client(db, RaisingLLM()))
    (record,) = ask_records(caplog)
    line = json.loads(record.getMessage())
    assert line["status"] == "llm_unavailable"
    assert "total_ms" in line


def test_the_question_is_not_logged_by_default(db, caplog):
    with caplog.at_level(logging.DEBUG):
        ask(make_client(db, FakeLLM(answered())), "Which club is the secret-question-marker oldest?")
    assert "secret-question-marker" not in caplog.text
    assert "question" not in json.loads(ask_records(caplog)[0].getMessage())


def test_the_question_is_logged_when_log_questions_is_1(db, caplog, monkeypatch):
    monkeypatch.setenv("LOG_QUESTIONS", "1")
    get_settings.cache_clear()
    with caplog.at_level(logging.INFO, logger="app.routes.ask"):
        ask(make_client(db, FakeLLM(answered())), "Which club is oldest?")
    assert json.loads(ask_records(caplog)[0].getMessage())["question"] == "Which club is oldest?"


def test_a_fake_key_in_the_environment_reaches_neither_the_response_nor_any_log_record(db, caplog, monkeypatch):
    key = "fake-key-0123456789"
    monkeypatch.setenv("GEMINI_API_KEY", key)
    sent_with = []

    def upstream(request: httpx.Request) -> httpx.Response:
        sent_with.append(request.headers["x-goog-api-key"])
        return httpx.Response(500, text=f"upstream error that echoes {key}")

    provider = get_provider(get_settings(), transport=httpx.MockTransport(upstream))
    with caplog.at_level(logging.DEBUG):
        response = ask(make_client(db, provider))
    assert sent_with == [key, key]  # the key was really in play: it went out to the primary and the fallback
    assert response.status_code == 502
    assert key not in response.text
    assert caplog.records  # the check below is not vacuous
    assert key not in caplog.text
    assert all(key not in str(record.args) for record in caplog.records)


# --- startup wiring ---


def test_startup_builds_the_provider_with_the_factory(monkeypatch, small_db_file):
    monkeypatch.setenv("DATA_PATH", str(small_db_file))
    monkeypatch.setenv("GEMINI_API_KEY", "test-key")
    app = create_app()
    with TestClient(app):
        assert isinstance(app.state.llm, GeminiProvider)


def test_startup_fails_naming_the_key_when_it_is_missing(monkeypatch, small_db_file):
    monkeypatch.setenv("DATA_PATH", str(small_db_file))
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    with pytest.raises(ValueError, match="GEMINI_API_KEY"), TestClient(create_app()):
        pass


def test_an_ask_runs_end_to_end_on_the_real_startup_wiring_and_logs_to_stdout(monkeypatch, small_db_file, capsys):
    monkeypatch.setenv("DATA_PATH", str(small_db_file))
    monkeypatch.setenv("GEMINI_API_KEY", "test-key")
    app = create_app()
    with TestClient(app) as client:
        app.dependency_overrides[get_llm] = lambda: FakeLLM(answered())  # only the network is faked
        body = ask(client).json()
    assert body["rows"] == [{"name": "Ajax", "founded": 1900}, {"name": "Benfica", "founded": 1904}]
    (line,) = [line for line in capsys.readouterr().out.splitlines() if line.startswith("{")]
    assert json.loads(line)["status"] == "answered"


# --- rows that are not what the model wrote ---


def test_two_columns_with_the_same_name_both_reach_the_response_under_distinct_names(db):
    sql = "SELECT a.name, b.name FROM clubs a JOIN clubs b ON a.founded < b.founded"
    body = ask(make_client(db, FakeLLM(answered(chart_spec={"type": "table"}, sql=sql)))).json()
    assert body["rows"] == [{"name": "Ajax", "name_2": "Benfica"}]


def test_non_finite_floats_come_back_as_null_not_as_a_server_error(db):
    sql = "SELECT name, 'nan'::DOUBLE AS ratio, 'inf'::DOUBLE AS big, '-inf'::DOUBLE AS small FROM clubs LIMIT 1"
    response = ask(make_client(db, FakeLLM(answered(chart_spec={"type": "table"}, sql=sql))))
    assert response.status_code == 200
    assert response.json()["rows"] == [{"name": "Ajax", "ratio": None, "big": None, "small": None}]
