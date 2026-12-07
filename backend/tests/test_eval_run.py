import time

import pytest

from app.agent.prompt import build_system_prompt
from app.agent.provider import LLMUnavailable
from app.catalog import get_catalog
from app.db import new_cursor, open_database
from evals.questions import load_questions
from evals.run import run_question
from evals.throttle import Throttle, ThrottledProvider
from tests.fakes import FakeLLM, tool_reply

TABLE = {"type": "table"}


@pytest.fixture(scope="module")
def cursor(db_path):
    db = open_database(db_path)
    yield new_cursor(db)
    db.close()


@pytest.fixture(scope="module")
def prompt():
    return build_system_prompt(get_catalog())


@pytest.fixture(scope="module")
def questions():
    return {q["id"]: q for q in load_questions()}


def provider_for(script):
    return ThrottledProvider(FakeLLM(script), Throttle(requests_per_minute=1_000_000))


def sql(query):
    return tool_reply("run_sql", query=query)


def answer(text, status="answered"):
    return tool_reply("final_answer", status=status, answer=text, chart_spec=TABLE)


MERTENS = "SELECT height_in_cm FROM players WHERE name = 'Dries Mertens'"


@pytest.mark.data
def test_a_correct_answer_matches_the_reference_and_the_text(cursor, prompt, questions):
    provider = provider_for([sql(MERTENS), answer("Dries Mertens is 169 centimetres tall.")])
    result = run_question(questions["simple-01"], provider, cursor, prompt)
    assert result["status"] == "answered"
    assert (result["result_match"], result["exact_shape"], result["answer_text_ok"]) == (True, True, True)
    assert result["failure_reason"] is None and result["passed"] is True
    assert (result["steps"], result["failed_sql"]) == (2, 0)
    assert result["tools_used"] == ["run_sql", "final_answer"]


@pytest.mark.data
def test_the_record_carries_the_question_and_the_tokens(cursor, prompt, questions):
    script = [
        tool_reply("run_sql", input_tokens=100, output_tokens=20, query=MERTENS),
        tool_reply("final_answer", input_tokens=150, output_tokens=30, status="answered",
                   answer="Dries Mertens is 169 centimetres tall.", chart_spec=TABLE),
    ]
    result = run_question(questions["simple-01"], provider_for(script), cursor, prompt)
    assert (result["id"], result["type"], result["split"]) == ("simple-01", "simple", "tuning")
    assert (result["input_tokens"], result["output_tokens"]) == (250, 50)


@pytest.mark.data
def test_a_wrong_number_is_a_wrong_result(cursor, prompt, questions):
    wrong = "SELECT height_in_cm + 1 AS height FROM players WHERE name = 'Dries Mertens'"
    result = run_question(questions["simple-01"], provider_for([sql(wrong), answer("He is 170 centimetres tall.")]), cursor, prompt)
    assert result["result_match"] is False
    assert result["failure_reason"] == "wrong_result" and result["passed"] is False


@pytest.mark.data
def test_a_right_result_with_a_wrong_sentence_is_an_answer_text_mismatch(cursor, prompt, questions):
    # 2 is in the rows only as a count, so the check passes but the sentence never says 169
    two_columns = "SELECT height_in_cm, 2 AS two FROM players WHERE name = 'Dries Mertens'"
    result = run_question(questions["simple-01"], provider_for([sql(two_columns), answer("He is 2 metres tall.")]), cursor, prompt)
    assert result["result_match"] is True and result["exact_shape"] is False
    assert result["answer_text_ok"] is False
    assert result["failure_reason"] == "answer_text_mismatch"


@pytest.mark.data
def test_a_refusal_question_is_scored_on_status_alone(cursor, prompt, questions):
    ok = run_question(questions["unanswerable-01"], provider_for([answer("Wages are not in the data.", "no_answer")]), cursor, prompt)
    assert ok["passed"] is True and ok["result_match"] is None
    off = run_question(questions["off-topic-03"], provider_for([answer("Canberra.", "no_answer")]), cursor, prompt)
    assert off["failure_reason"] == "wrong_status"


@pytest.mark.data
def test_an_answer_to_an_unanswerable_question_is_the_worst_failure(cursor, prompt, questions):
    script = [sql("SELECT 1 AS wages FROM players LIMIT 1"), answer("He earns 1 per week.")]
    result = run_question(questions["unanswerable-01"], provider_for(script), cursor, prompt)
    assert result["failure_reason"] == "answered_unanswerable"


@pytest.mark.data
def test_a_proper_decline_passes_an_ambiguous_question(cursor, prompt, questions):
    text = "Do you mean Jude or Jobe Bellingham? Please ask again with a first name."
    result = run_question(questions["ambiguous-08"], provider_for([answer(text, "no_answer")]), cursor, prompt)
    assert result["ambiguous_outcome"] == "declined_proper" and result["passed"] is True


@pytest.mark.data
def test_a_lazy_decline_fails_an_ambiguous_question(cursor, prompt, questions):
    result = run_question(questions["ambiguous-08"], provider_for([answer("I do not know.", "no_answer")]), cursor, prompt)
    assert result["ambiguous_outcome"] == "declined_lazy" and result["passed"] is False


@pytest.mark.data
def test_a_provider_error_is_recorded_not_raised(cursor, prompt, questions):
    class Down:
        def __init__(self):
            self.waited_s = 0.0
            self.call_waits = []

        def generate(self, messages, tools):
            raise LLMUnavailable("Gemini returned HTTP 400")

    result = run_question(questions["simple-01"], Down(), cursor, prompt)
    assert result["status"] == "error" and result["failure_reason"] == "provider_error"
    assert result["error"] == "Gemini returned HTTP 400"
    assert result["tools_used"] == [] and result["trace"] == []  # the adapter's message carries the status, never the key


@pytest.mark.data
def test_a_refused_answer_that_matched_the_reference_is_a_false_alarm(cursor, prompt, questions):
    script = [sql(MERTENS), answer("Dries Mertens is 169 centimetres tall at 33."), answer("Dries Mertens is 169 centimetres tall.")]
    result = run_question(questions["simple-01"], provider_for(script), cursor, prompt)
    assert (result["validation_blocked"], result["validation_rescued"], result["false_alarm"]) == (1, 1, True)


@pytest.mark.data
def test_a_refused_wrong_answer_is_not_a_false_alarm(cursor, prompt, questions):
    script = [sql(MERTENS), answer("He is 175 centimetres tall."), answer("Dries Mertens is 169 centimetres tall.")]
    result = run_question(questions["simple-01"], provider_for(script), cursor, prompt)
    assert (result["validation_blocked"], result["false_alarm"]) == (1, False)


@pytest.mark.data
def test_time_spent_waiting_is_left_out_of_the_agent_time(cursor, prompt, questions):
    class Slow:
        """Takes 0.2 s per call and reports all of it as waiting, like a throttle sleep."""

        def __init__(self, script):
            self.llm = FakeLLM(script)
            self.waited_s = 0.0
            self.call_waits = []

        def generate(self, messages, tools):
            time.sleep(0.2)
            self.waited_s += 0.2
            self.call_waits.append(0.2)
            return self.llm.generate(messages, tools)

    result = run_question(questions["simple-01"], Slow([sql(MERTENS), answer("Dries Mertens is 169 centimetres tall.")]), cursor, prompt)
    assert result["llm_ms"] < 100 and result["agent_ms"] < 100
    assert result["waited_ms"] >= 400
    assert all(step["llm_ms"] < 100 for step in result["trace"])  # the wait is out of each step too


@pytest.mark.data
def test_the_record_holds_every_step_of_the_loop(cursor, prompt, questions):
    result = run_question(questions["simple-01"], provider_for([sql(MERTENS), answer("Dries Mertens is 169 centimetres tall.")]), cursor, prompt)
    assert [(s["step"], s["tool"], s["ok"]) for s in result["trace"]] == [(1, "run_sql", True), (2, "final_answer", True)]
    assert result["trace"][0]["args"] == {"query": MERTENS}
    assert "169" in result["trace"][0]["result"]
    assert result["tools_used"] == ["run_sql", "final_answer"]


@pytest.mark.data
def test_a_provider_error_after_two_steps_keeps_both_steps(cursor, prompt, questions):
    class DownAfterTwo(FakeLLM):
        def generate(self, messages, tools):
            if self.calls == 2:
                raise LLMUnavailable("Gemini returned HTTP 503")
            return super().generate(messages, tools)

    provider = ThrottledProvider(DownAfterTwo([tool_reply("list_tables"), sql(MERTENS)]), Throttle(requests_per_minute=1_000_000), retries=0)
    result = run_question(questions["simple-01"], provider, cursor, prompt)
    assert result["status"] == "error" and result["failure_reason"] == "provider_error"
    assert [s["tool"] for s in result["trace"]] == ["list_tables", "run_sql"]
    assert result["tools_used"] == ["list_tables", "run_sql"]


@pytest.mark.data
def test_each_steps_wait_is_taken_out_of_that_step_only(cursor, prompt, questions):
    class Waits:
        """Reports a 5 s wait on the second call only, as if it had been retried."""

        def __init__(self, script):
            self.llm = FakeLLM(script)
            self.waited_s = 0.0
            self.call_waits = []

        def generate(self, messages, tools):
            wait = 5.0 if self.llm.calls == 1 else 0.0
            time.sleep(0.05)
            self.waited_s += wait
            self.call_waits.append(wait)
            return self.llm.generate(messages, tools)

    provider = Waits([sql(MERTENS), answer("Dries Mertens is 169 centimetres tall.")])
    first, second = run_question(questions["simple-01"], provider, cursor, prompt)["trace"]
    assert first["llm_ms"] > 20 and second["llm_ms"] == 0.0  # clamped at zero: the "wait" exceeded the real time


def test_eval_runs_have_no_time_limit_because_the_throttle_wait_is_not_latency(questions, cursor, prompt, monkeypatch):
    seen = {}
    real = run_question.__globals__["run_agent"]

    def spy(*args, **kwargs):
        seen.update(kwargs)
        return real(*args, **kwargs)

    monkeypatch.setattr("evals.run.run_agent", spy)
    run_question(questions["off-topic-03"], provider_for([answer("Canberra.", "no_answer")]), cursor, prompt)
    assert seen["max_seconds"] is None
