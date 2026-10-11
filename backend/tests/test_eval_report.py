import pytest

from evals.report import render_markdown, render_trace, summarise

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


def step(n=1, tool="run_sql", **overrides) -> dict:
    base = {
        "step": n, "tool": tool, "args": {"query": "SELECT 1"}, "text": None, "input_tokens": 100, "output_tokens": 5,
        "llm_ms": 120.5, "tool_ms": 3.2, "result": '{"rows": [[1]]}', "result_chars": 15, "ok": True,
    }
    return {**base, **overrides}


RUN = {"run": 2, "model": "m", "model_id": "id"}


def test_old_results_without_a_trace_still_summarise_and_say_so_in_the_trace_file():
    old = result(question="Q?")
    assert "trace" not in old
    assert summarise([old], PRICE)["total"]["n"] == 1
    assert "no trace recorded" in render_trace({**RUN, "results": [old]})


def test_the_trace_file_shows_each_question_and_each_step_in_order():
    done = result(id="simple-01", question="How tall is he?", trace=[step(1), step(2, "final_answer", args={"status": "answered"}, result="He is tall.")])
    text = render_trace({**RUN, "results": [done]})
    assert "## simple-01" in text and "How tall is he?" in text
    assert "expected answered, got answered" in text and "pass" in text
    assert text.index("Step 1: run_sql") < text.index("Step 2: final_answer")
    assert "SELECT 1" in text and "100 in / 5 out tokens" in text and "model 120 ms" in text and "tool 3 ms" in text


def test_a_failed_step_a_text_reply_and_a_clipped_result_are_marked():
    failed = failing(id="q-2", question="Q?", trace=[
        step(1, None, args=None, text="Let me think.", ok=False, tool_ms=None, result="Reply with a tool call only."),
        step(2, result="x" * 2000, result_chars=9000, ok=False),
    ])
    text = render_trace({**RUN, "results": [failed]})
    assert "FAIL wrong_result" in text
    assert "Step 1: no tool call" in text and "Let me think." in text
    assert "not ok" in text and "clipped, 9000 characters" in text
