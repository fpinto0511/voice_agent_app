import pytest

from evals.report import render_markdown, summarise

PRICE = {"input_per_million": 0.10, "output_per_million": 0.40}


def result(**overrides) -> dict:
    """One passing answered record; tests override what they need."""
    base = {
        "id": "q", "type": "simple", "split": "tuning", "status": "answered", "expected_status": "answered",
        "steps": 2, "failed_sql": 0, "agent_ms": 1000.0, "input_tokens": 1000, "output_tokens": 500,
        "validation_blocked": 0, "validation_rescued": 0, "false_alarm": False,
        "result_match": True, "exact_shape": True, "answer_text_ok": True,
        "failure_reason": None, "passed": True, "tools_used": ["run_sql", "final_answer"],
    }
    return {**base, **overrides}


def failing(reason="wrong_result", **overrides) -> dict:
    return result(result_match=False, exact_shape=False, answer_text_ok=False, failure_reason=reason, passed=False, **overrides)


def test_the_counts_are_k_of_n_per_type_and_in_total():
    results = [result(), result(), result(exact_shape=False, answer_text_ok=False, failure_reason="answer_text_mismatch", passed=False),
               failing(), result(type="join")]
    summary = summarise(results, PRICE)
    simple = summary["by_type"]["simple"]
    assert (simple["n"], simple["result_ok"]) == (4, 3)  # a text mismatch still has the right result
    assert (simple["answer_text"]["k"], simple["answer_text"]["n"]) == (2, 3)
    assert (simple["exact_shape"]["k"], simple["exact_shape"]["n"]) == (2, 3)
    assert (summary["total"]["n"], summary["total"]["result_ok"], summary["total"]["passed"]) == (5, 4, 3)


def test_failures_are_counted_by_reason_and_add_up_to_the_failed_questions():
    results = [result(), failing(), failing(), failing("wrong_status", status="no_answer"), failing("provider_error", status="error")]
    summary = summarise(results, PRICE)
    assert summary["total"]["failures"] == {"wrong_result": 2, "wrong_status": 1, "provider_error": 1}
    assert sum(summary["total"]["failures"].values()) == summary["total"]["n"] - summary["total"]["passed"]


def test_number_check_statistics_blocked_rescued_and_false_alarms():
    results = [
        result(),
        result(validation_blocked=1, validation_rescued=1),
        result(validation_blocked=1, validation_rescued=1, false_alarm=True),
        failing("number_check_blocked", status="no_answer", validation_blocked=2),
    ]
    checks = summarise(results, PRICE)["total"]["number_check"]
    assert checks == {"blocked": 4, "rescued": 2, "false_alarms": 1}  # 0 + 1 + 1 + 2 refused answers


def test_latency_percentiles_use_agent_time_and_skip_provider_errors():
    results = [result(agent_ms=float(ms)) for ms in range(1, 101)] + [failing("provider_error", status="error", agent_ms=0.0)]
    total = summarise(results, PRICE)["total"]
    assert (total["p50_ms"], total["p95_ms"]) == (50.0, 95.0)


def test_cost_per_question_is_the_mean_equivalent_price():
    results = [result(), result(input_tokens=2000, output_tokens=1000)]
    assert summarise(results, PRICE)["total"]["cost_per_question"] == pytest.approx((0.0003 + 0.0006) / 2)


def test_the_steps_and_failed_sql_distributions_are_kept():
    results = [result(steps=2), result(steps=2), result(steps=3, failed_sql=1)]
    total = summarise(results, PRICE)["total"]
    assert total["steps"] == {2: 2, 3: 1}
    assert total["failed_sql_counts"] == {0: 2, 1: 1}


def test_the_markdown_shows_k_of_n_per_type_and_the_failure_counts():
    results = [result(), result(), failing(), result(type="join")]
    meta = {"date": "2026-10-12", "model": "gemini-flash", "model_id": "gemini-3.8-flash", "run": 1, "git_sha": "abc123"}
    text = render_markdown(meta, {"tuning": summarise(results, PRICE)})
    assert "2 of 3" in text and "1 of 1" in text
    assert "wrong_result" in text and "gemini-3.8-flash" in text and "abc123" in text


def test_tool_calls_are_counted_and_find_entity_use_is_counted_per_question():
    results = [
        result(tools_used=["find_entity", "run_sql", "final_answer"]),
        result(tools_used=["find_entity", "find_entity", "run_sql", "final_answer"]),
        result(),
        result(tools_used=[]),  # a provider error
    ]
    total = summarise(results, PRICE)["total"]
    assert total["tool_calls"] == {"find_entity": 3, "run_sql": 3, "final_answer": 3}
    assert total["questions_using_find_entity"] == 2


def test_results_written_before_tools_were_recorded_still_summarise():
    old = result()
    del old["tools_used"]
    assert summarise([old], PRICE)["total"]["tool_calls"] == {}


def test_the_markdown_lists_the_tool_calls():
    meta = {"date": "2026-10-12", "model": "m", "model_id": "id", "run": 1, "git_sha": "abc"}
    text = render_markdown(meta, {"tuning": summarise([result(tools_used=["find_entity", "run_sql", "final_answer"])], PRICE)})
    assert "find_entity 1" in text and "run_sql 1" in text and "find_entity used in 1 of 1" in text
