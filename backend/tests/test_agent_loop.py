import time

import duckdb
import pytest

from app.agent import loop
from app.agent.loop import (
    MAX_FAILED_SQL,
    MAX_SECONDS,
    MAX_STEPS,
    NO_ANSWER_MESSAGE,
    run_agent,
)
from app.agent.provider import LLMReply, ToolCall
from app.db import new_cursor, open_database
from tests.fakes import FakeLLM, text_reply, tool_reply


@pytest.fixture(scope="module")
def small_db(tmp_path_factory):
    path = tmp_path_factory.mktemp("agent") / "small.duckdb"
    setup = duckdb.connect(str(path))
    setup.execute("CREATE TABLE clubs (name VARCHAR, founded INTEGER)")
    setup.execute("INSERT INTO clubs VALUES ('Ajax', 1900), ('Benfica', 1904)")
    setup.close()
    db = open_database(path)
    yield db
    db.close()


@pytest.fixture
def cursor(small_db):
    return new_cursor(small_db)


GOOD_SQL = "SELECT name FROM clubs ORDER BY founded"
BAD_SQL = "SELECT nope FROM clubs"
CHART = {"type": "table"}


def good_query():
    return tool_reply("run_sql", query=GOOD_SQL)


def bad_query():
    return tool_reply("run_sql", query=BAD_SQL)


def finish(status="answered", answer="Ajax is the oldest."):
    return tool_reply("final_answer", status=status, answer=answer, chart_spec=CHART)


def tool_messages(llm, call_index):
    return [m for m in llm.received[call_index] if m["role"] == "tool"]


def test_defaults_are_the_documented_limits():
    assert (MAX_STEPS, MAX_FAILED_SQL, MAX_SECONDS) == (10, 3, 30)


def test_happy_path_uses_all_tools_and_returns_sql_and_rows_of_the_query(cursor):
    llm = FakeLLM([
        tool_reply("list_tables"),
        tool_reply("describe_table", name="clubs"),
        good_query(),
        finish(),
    ])
    result = run_agent("Which club is oldest?", llm, cursor)
    assert result.status == "answered"
    assert result.answer == "Ajax is the oldest."
    assert result.sql == GOOD_SQL
    assert result.rows == [("Ajax",), ("Benfica",)]
    assert result.truncated is False
    assert result.chart_spec == CHART
    assert result.steps == 4
    assert result.failed_sql == 0


def test_the_tools_called_are_kept_in_order(cursor):
    llm = FakeLLM([tool_reply("list_tables"), tool_reply("describe_table", name="clubs"), good_query(), finish()])
    assert run_agent("q", llm, cursor).tools_used == ["list_tables", "describe_table", "run_sql", "final_answer"]


def test_an_unknown_tool_and_a_repeated_tool_are_kept_too(cursor):
    llm = FakeLLM([tool_reply("search_web", q="x"), good_query(), good_query(), finish()])
    assert run_agent("q", llm, cursor).tools_used == ["search_web", "run_sql", "run_sql", "final_answer"]


def test_a_step_with_no_tool_call_adds_nothing_to_the_tools_used(cursor):
    llm = FakeLLM([text_reply("thinking out loud"), good_query(), finish()])
    assert run_agent("q", llm, cursor).tools_used == ["run_sql", "final_answer"]


def test_first_message_is_the_question_and_the_system_prompt_comes_first_when_given(cursor):
    llm = FakeLLM([finish("off_topic", "Football only.")])
    run_agent("Hello?", llm, cursor, system_prompt="You are a football analyst.")
    assert llm.received[0] == [
        {"role": "system", "content": "You are a football analyst."},
        {"role": "user", "content": "Hello?"},
    ]


def test_tool_results_reach_the_llm_on_the_next_call(cursor):
    llm = FakeLLM([tool_reply("list_tables"), finish("no_answer", "x")])
    run_agent("q", llm, cursor)
    (message,) = tool_messages(llm, 1)
    assert message["name"] == "list_tables"
    assert message["tool_call_id"] == "call-list_tables"
    assert "clubs" in message["content"] or "players" in message["content"]


def test_never_finishing_returns_no_answer_after_exactly_ten_steps(cursor):
    llm = FakeLLM([tool_reply("list_tables")] * 15)
    result = run_agent("q", llm, cursor)
    assert result.status == "no_answer"
    assert result.answer == NO_ANSWER_MESSAGE
    assert result.sql is None and result.rows == []
    assert llm.calls == 10 and result.steps == 10


def test_finishing_on_step_ten_still_works(cursor):
    llm = FakeLLM([good_query()] + [tool_reply("list_tables")] * 8 + [finish()])
    result = run_agent("q", llm, cursor)
    assert result.status == "answered"
    assert result.steps == 10


def test_a_run_past_the_time_limit_starts_no_new_step(cursor):
    llm = SlowLLM([tool_reply("list_tables")] * 10)
    result = run_agent("q", llm, cursor, max_seconds=0.12)
    assert result.status == "no_answer" and result.answer == NO_ANSWER_MESSAGE
    assert result.sql is None and result.rows == []
    assert 1 <= llm.calls <= 3 and result.steps == llm.calls  # a slow machine may stretch a sleep: fewer calls, never more


def test_no_time_limit_lets_the_step_limit_decide(cursor):
    llm = SlowLLM([tool_reply("list_tables")] * 3 + [good_query(), finish()])
    assert run_agent("q", llm, cursor, max_seconds=None).status == "answered"


def test_a_lower_step_limit_shifts_the_boundary(cursor):
    script = [tool_reply("list_tables"), good_query(), finish()]
    assert run_agent("q", FakeLLM(script), cursor, max_steps=3).status == "answered"
    llm = FakeLLM(script)
    assert run_agent("q", llm, cursor, max_steps=2).status == "no_answer"
    assert llm.calls == 2


def test_third_failed_sql_returns_no_answer_without_another_llm_call(cursor):
    llm = FakeLLM([bad_query()] * 5)
    result = run_agent("q", llm, cursor)
    assert result.status == "no_answer"
    assert result.answer == NO_ANSWER_MESSAGE
    assert result.failed_sql == 3
    assert llm.calls == 3


def test_two_failures_then_a_success_answers_with_the_rows_of_the_last_success(cursor):
    llm = FakeLLM([bad_query(), bad_query(), good_query(), finish()])
    result = run_agent("q", llm, cursor)
    assert result.status == "answered"
    assert result.failed_sql == 2
    assert result.sql == GOOD_SQL
    assert result.rows == [("Ajax",), ("Benfica",)]


def test_a_failure_after_a_success_does_not_replace_the_last_successful_rows(cursor):
    llm = FakeLLM([good_query(), bad_query(), finish()])
    result = run_agent("q", llm, cursor)
    assert result.sql == GOOD_SQL
    assert result.rows == [("Ajax",), ("Benfica",)]


def test_the_duckdb_error_text_goes_back_to_the_llm(cursor):
    llm = FakeLLM([bad_query(), good_query(), finish()])
    run_agent("q", llm, cursor)
    (message,) = tool_messages(llm, 1)
    assert "nope" in message["content"]  # DuckDB: Referenced column "nope" not found ...


def test_a_rejected_statement_counts_as_failed_sql_and_the_reason_goes_back(cursor):
    llm = FakeLLM([tool_reply("run_sql", query="DROP TABLE clubs"), finish("no_answer", "x")])
    result = run_agent("q", llm, cursor)
    assert result.failed_sql == 1
    assert "Only SELECT" in tool_messages(llm, 1)[0]["content"]


def test_unknown_tool_name_goes_back_as_an_error_and_the_loop_continues(cursor):
    llm = FakeLLM([tool_reply("drop_everything"), finish("off_topic", "Football only.")])
    result = run_agent("q", llm, cursor)
    assert result.status == "off_topic"
    assert "Unknown tool 'drop_everything'" in tool_messages(llm, 1)[0]["content"]


def test_bad_arguments_go_back_as_an_error_and_the_loop_continues(cursor):
    llm = FakeLLM([tool_reply("describe_table"), finish("off_topic", "x")])
    result = run_agent("q", llm, cursor)
    assert result.status == "off_topic"
    assert "name" in tool_messages(llm, 1)[0]["content"]


def test_a_tool_call_with_no_arguments_at_all_is_an_error_not_a_crash(cursor):
    reply = LLMReply(tool_call=ToolCall(id="c1", name="run_sql", args=None))
    llm = FakeLLM([reply, finish("off_topic", "x")])
    result = run_agent("q", llm, cursor)
    assert result.status == "off_topic"
    assert "query" in tool_messages(llm, 1)[0]["content"]


@pytest.mark.parametrize("status", ["off_topic", "no_answer"])
def test_off_topic_and_no_answer_pass_through_with_no_sql_or_rows(cursor, status):
    result = run_agent("q", FakeLLM([good_query(), finish(status, "Cannot help.")]), cursor)
    assert (result.status, result.answer) == (status, "Cannot help.")
    assert result.sql is None
    assert result.rows == []
    assert result.truncated is False


def test_answered_without_a_successful_query_is_sent_back_and_counts_as_a_step(cursor):
    llm = FakeLLM([finish(), good_query(), finish()])
    result = run_agent("q", llm, cursor)
    assert result.status == "answered"
    assert result.steps == 3
    assert "run_sql" in tool_messages(llm, 1)[0]["content"]


def test_answered_after_only_failed_queries_is_also_sent_back(cursor):
    llm = FakeLLM([bad_query(), finish(), finish("no_answer", "x")])
    result = run_agent("q", llm, cursor)
    assert result.status == "no_answer"
    assert "run_sql" in tool_messages(llm, 2)[-1]["content"]


def test_plain_text_reply_counts_as_a_step_and_the_model_is_told_to_use_a_tool(cursor):
    llm = FakeLLM([text_reply("Ajax, I think."), good_query(), finish()])
    result = run_agent("q", llm, cursor)
    assert result.status == "answered"
    assert result.steps == 3
    last = llm.received[1][-1]
    assert last["role"] == "user" and "tool" in last["content"]


def test_token_usage_is_summed_across_calls(cursor):
    llm = FakeLLM([
        tool_reply("list_tables", input_tokens=100, output_tokens=10),
        tool_reply("final_answer", input_tokens=150, output_tokens=20, status="off_topic", answer="x"),
    ])
    result = run_agent("q", llm, cursor)
    assert (result.usage.input_tokens, result.usage.output_tokens) == (250, 30)


def test_truncated_flag_comes_from_the_last_successful_query(small_db):
    cursor = new_cursor(small_db)
    llm = FakeLLM([good_query(), finish()])
    # max_rows=1 makes the sandbox cut the 2-row result
    result = run_agent("q", llm, cursor, max_rows=1)
    assert result.rows == [("Ajax",)]
    assert result.truncated is True


# --- answer validation (FR-BE-16, FR-BE-60) ---

def answer_with(text):
    return finish(answer=text)


def test_a_valid_answer_is_not_counted_as_blocked_or_rescued(cursor):
    result = run_agent("q", FakeLLM([good_query(), finish()]), cursor)
    assert (result.validation_blocked, result.validation_rescued) == (0, 0)


def test_a_400_character_answer_passes_without_a_retry(cursor):
    llm = FakeLLM([good_query(), answer_with("a" * 400)])
    result = run_agent("q", llm, cursor)
    assert result.status == "answered"
    assert llm.calls == 2
    assert result.validation_blocked == 0


def test_a_401_character_answer_triggers_a_retry_and_a_valid_second_answer_is_rescued(cursor):
    llm = FakeLLM([good_query(), answer_with("a" * 401), finish()])
    result = run_agent("q", llm, cursor)
    assert result.status == "answered"
    assert result.answer == "Ajax is the oldest."
    assert (result.validation_blocked, result.validation_rescued) == (1, 1)
    assert result.sql == GOOD_SQL


def test_the_length_retry_message_goes_back_as_the_result_of_the_final_answer_call(cursor):
    llm = FakeLLM([good_query(), answer_with("a" * 401), finish()])
    run_agent("q", llm, cursor)
    message = llm.received[2][-1]
    assert message["role"] == "tool" and message["tool_call_id"] == "call-final_answer"
    assert "401" in message["content"] and "400" in message["content"]


def test_an_unmatched_number_is_blocked_and_the_retry_message_names_it(cursor):
    llm = FakeLLM([good_query(), answer_with("Ajax won 77 titles."), finish()])
    result = run_agent("q", llm, cursor)
    assert result.status == "answered"
    assert (result.validation_blocked, result.validation_rescued) == (1, 1)
    assert "77" in llm.received[2][-1]["content"]


def test_a_number_that_is_in_the_rows_is_not_blocked(cursor):
    llm = FakeLLM([good_query(), answer_with("2 clubs found.")])  # 2 rows
    assert run_agent("q", llm, cursor).validation_blocked == 0


def test_a_number_from_the_question_is_not_blocked(cursor):
    llm = FakeLLM([good_query(), answer_with("Here are the top 7 clubs.")])
    assert run_agent("What are the top 7 clubs?", llm, cursor).validation_blocked == 0


def test_refused_answers_are_kept_for_the_eval_report(cursor):
    llm = FakeLLM([good_query(), answer_with("Ajax won 77."), answer_with("Ajax won 88.")])
    assert run_agent("q", llm, cursor).refused_answers == ["Ajax won 77.", "Ajax won 88."]


def test_no_refused_answers_when_the_first_answer_passes(cursor):
    llm = FakeLLM([good_query(), finish()])
    assert run_agent("q", llm, cursor).refused_answers == []


def test_two_failures_return_no_answer_with_the_fixed_message(cursor):
    llm = FakeLLM([good_query(), answer_with("Ajax won 77."), answer_with("Ajax won 88.")])
    result = run_agent("q", llm, cursor)
    assert result.status == "no_answer"
    assert result.answer == NO_ANSWER_MESSAGE
    assert result.sql is None and result.rows == []
    assert (result.validation_blocked, result.validation_rescued) == (2, 0)
    assert llm.calls == 3


def test_the_retry_is_shared_by_both_checks(cursor):
    llm = FakeLLM([good_query(), answer_with("a" * 401), answer_with("Ajax won 77."), finish()])
    result = run_agent("q", llm, cursor)
    assert result.status == "no_answer"
    assert llm.calls == 3


def test_an_answer_that_is_both_too_long_and_has_a_bad_number_gets_one_message_naming_both(cursor):
    llm = FakeLLM([good_query(), answer_with("77 " + "a" * 400), finish()])
    result = run_agent("q", llm, cursor)
    assert result.validation_blocked == 1
    content = llm.received[2][-1]["content"]
    assert "400" in content and "77" in content


def test_off_topic_and_no_answer_are_not_validated(cursor):
    result = run_agent("q", FakeLLM([finish("off_topic", "99 " + "a" * 500)]), cursor)
    assert result.status == "off_topic"
    assert result.validation_blocked == 0


def test_each_validation_failure_is_logged_without_the_answer_text(cursor, caplog):
    llm = FakeLLM([good_query(), answer_with("Ajax won 77 titles."), finish()])
    with caplog.at_level("WARNING", logger="app.agent.loop"):
        run_agent("q", llm, cursor)
    (record,) = caplog.records
    assert "77" in record.getMessage()
    assert "titles" not in record.getMessage()


def test_the_result_keeps_the_columns_and_types_of_the_answering_query(cursor):
    result = run_agent("q", FakeLLM([good_query(), finish()]), cursor)
    assert result.columns == ["name"]
    assert result.column_types == ["VARCHAR"]


class SlowLLM(FakeLLM):
    def generate(self, messages, tools):
        time.sleep(0.05)
        return super().generate(messages, tools)


def test_llm_time_is_summed_over_every_call(cursor):
    llm = SlowLLM([tool_reply("list_tables"), good_query(), finish()])
    # Margin: the Windows clock ticks every ~15 ms and sleep() can return a little early.
    assert run_agent("q", llm, cursor).llm_ms >= 3 * 40


def test_sql_time_covers_failed_and_successful_queries(cursor, monkeypatch):
    real_run_query = loop.run_query

    def slow_run_query(*args, **kwargs):
        time.sleep(0.05)
        return real_run_query(*args, **kwargs)

    monkeypatch.setattr(loop, "run_query", slow_run_query)
    result = run_agent("q", FakeLLM([bad_query(), good_query(), finish()]), cursor)
    assert result.sql_ms >= 2 * 40


LITERAL_SQL = "SELECT 21.70 AS draw_percentage"
DRAW_ANSWER = "21.7 percent of games ended in a draw."


def test_a_final_answer_on_a_literal_only_query_is_refused_and_the_model_is_told_why(cursor):
    llm = FakeLLM([
        tool_reply("run_sql", query=LITERAL_SQL),
        answer_with(DRAW_ANSWER),
        good_query(),
        finish(),
    ])
    run_agent("What percentage of games ended in a draw?", llm, cursor)
    message = llm.received[2][-1]
    assert message["role"] == "tool" and message["tool_call_id"] == "call-final_answer"
    assert "did not read any of the data tables" in message["content"]
    assert "run_sql" in message["content"]


def test_the_literal_never_becomes_the_sql_or_rows_of_the_answer(cursor):
    llm = FakeLLM([tool_reply("run_sql", query=LITERAL_SQL), answer_with(DRAW_ANSWER), good_query(), finish()])
    result = run_agent("What percentage of games ended in a draw?", llm, cursor)
    assert result.status == "answered"
    assert result.sql == GOOD_SQL
    assert result.rows == [("Ajax",), ("Benfica",)]
    assert result.validation_blocked == 0  # a different refusal: it does not use the validation retry


def test_a_literal_refusal_is_counted(cursor):
    llm = FakeLLM([tool_reply("run_sql", query=LITERAL_SQL), answer_with(DRAW_ANSWER), good_query(), finish()])
    result = run_agent("What percentage of games ended in a draw?", llm, cursor)
    assert result.status == "answered"
    assert result.literal_refused == 1


def test_no_literal_refusal_counts_zero(cursor):
    result = run_agent("q", FakeLLM([good_query(), finish()]), cursor)
    assert result.status == "answered"
    assert result.literal_refused == 0


def test_a_model_that_keeps_answering_from_a_literal_ends_with_no_answer(cursor):
    llm = FakeLLM([tool_reply("run_sql", query=LITERAL_SQL)] + [answer_with(DRAW_ANSWER)] * 9)
    result = run_agent("What percentage of games ended in a draw?", llm, cursor)
    assert result.status == "no_answer"
    assert result.answer == NO_ANSWER_MESSAGE
    assert result.sql is None and result.rows == []
    assert llm.calls == MAX_STEPS


def test_a_literal_query_run_after_the_real_one_is_refused_too(cursor):
    llm = FakeLLM([good_query(), tool_reply("run_sql", query=LITERAL_SQL), finish(), good_query(), finish()])
    result = run_agent("q", llm, cursor)
    assert result.status == "answered"
    assert result.sql == GOOD_SQL
    assert result.steps == 5


def test_an_aggregate_over_a_table_is_not_refused(cursor):
    count = tool_reply("run_sql", query="SELECT count(*) AS n FROM clubs")  # no scan in the plan, a table in the query
    result = run_agent("How many clubs?", FakeLLM([count, answer_with("There are 2 clubs.")]), cursor)
    assert result.status == "answered"
    assert result.steps == 2


# --- progress and stopping (FR-ST-22, FR-ST-24) ---


def test_progress_reports_a_stage_for_every_step_of_the_loop(cursor):
    llm = FakeLLM([tool_reply("list_tables"), tool_reply("describe_table", name="clubs"), good_query(), finish()])
    events = []
    run_agent("Which club is oldest?", llm, cursor, on_progress=lambda stage, step: events.append((stage, step)))
    assert events == [
        ("thinking", 1), ("reading_schema", 1),
        ("thinking", 2), ("reading_schema", 2),
        ("thinking", 3), ("running_query", 3),
        ("thinking", 4), ("writing_answer", 4),
    ]  # fmt: skip


def test_a_run_sql_after_a_failed_one_is_a_retry(cursor):
    llm = FakeLLM([bad_query(), good_query(), finish()])
    events = []
    run_agent("Which club is oldest?", llm, cursor, on_progress=lambda stage, step: events.append((stage, step)))
    assert [stage for stage, _ in events if "query" in stage] == ["running_query", "retrying_query"]


def test_the_first_progress_event_comes_before_the_first_llm_call(cursor):
    order = []
    llm = FakeLLM([finish("off_topic")])
    original = llm.generate
    llm.generate = lambda messages, tools: order.append("llm") or original(messages, tools)
    run_agent("Hi", llm, cursor, on_progress=lambda stage, step: order.append(stage))
    assert order[:2] == ["thinking", "llm"]


def test_should_stop_between_steps_ends_the_loop_without_another_llm_call(cursor):
    llm = FakeLLM([tool_reply("list_tables"), tool_reply("list_tables"), finish()])
    run_agent("Which club is oldest?", llm, cursor, should_stop=lambda: llm.calls >= 1)
    assert llm.calls == 1


def test_the_trace_has_one_entry_per_step_with_the_facts_of_that_step(cursor):
    llm = FakeLLM([
        tool_reply("list_tables", input_tokens=10, output_tokens=2),
        tool_reply("run_sql", input_tokens=20, output_tokens=5, query=GOOD_SQL),
        tool_reply("final_answer", input_tokens=30, output_tokens=7, status="answered", answer="Ajax is the oldest.", chart_spec=CHART),
    ])
    result = run_agent("Which club is oldest?", llm, cursor)
    assert len(result.trace) == result.steps == 3
    assert [(s.step, s.tool, s.ok) for s in result.trace] == [(1, "list_tables", True), (2, "run_sql", True), (3, "final_answer", True)]
    assert result.trace[1].args == {"query": GOOD_SQL}
    assert (result.trace[1].input_tokens, result.trace[1].output_tokens) == (20, 5)
    assert all(s.llm_ms >= 0 for s in result.trace)
    assert result.trace[1].tool_ms >= 0 and result.trace[0].tool_ms is None  # only run_sql is timed
    assert "Ajax" in result.trace[1].result  # what the model was sent back
    assert result.trace[2].result == "Ajax is the oldest."  # the accepted answer ends the loop, nothing is sent back


def test_a_failed_query_is_not_ok_and_keeps_the_duckdb_error(cursor):
    result = run_agent("q", FakeLLM([bad_query(), good_query(), finish()]), cursor)
    failed = result.trace[0]
    assert failed.ok is False and "nope" in failed.result
    assert failed.tool_ms >= 0
    assert result.trace[1].ok is True


def test_a_refused_final_answer_records_the_refusal(cursor):
    result = run_agent("q", FakeLLM([finish(), good_query(), finish()]), cursor)  # answered without any query
    step = result.trace[0]
    assert step.tool == "final_answer" and step.ok is False
    assert "run_sql" in step.result


def test_a_reply_with_no_tool_call_is_a_null_tool_and_keeps_its_text(cursor):
    result = run_agent("q", FakeLLM([text_reply("Let me think."), good_query(), finish()]), cursor)
    step = result.trace[0]
    assert (step.tool, step.args, step.text, step.ok) == (None, None, "Let me think.", False)


def test_an_unknown_tool_and_refused_arguments_are_not_ok(cursor):
    result = run_agent("q", FakeLLM([tool_reply("search_web", q="x"), tool_reply("describe_table"), good_query(), finish()]), cursor)
    assert [(s.tool, s.ok) for s in result.trace[:2]] == [("search_web", False), ("describe_table", False)]


def test_a_long_result_is_clipped_and_says_its_original_length(cursor, monkeypatch):
    monkeypatch.setattr(loop.catalog, "list_tables", lambda: ["x" * 5000])
    step = run_agent("q", FakeLLM([tool_reply("list_tables"), good_query(), finish()]), cursor).trace[0]
    assert len(step.result) == 2000 and step.result_chars > 5000
    short = run_agent("q", FakeLLM([good_query(), finish()]), cursor).trace[0]
    assert short.result_chars == len(short.result)


def test_a_provider_error_carries_the_steps_taken_so_far(cursor):
    from app.agent.provider import LLMUnavailable

    class FailsThird(FakeLLM):
        def generate(self, messages, tools):
            if len(self.received) == 2:
                raise LLMUnavailable("down")
            return super().generate(messages, tools)

    with pytest.raises(LLMUnavailable) as failure:
        run_agent("q", FailsThird([tool_reply("list_tables"), good_query()]), cursor)
    assert [s.tool for s in failure.value.trace] == ["list_tables", "run_sql"]
