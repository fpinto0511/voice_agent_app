import datetime
import json

import pytest

from app.agent.tools import LLM_ROW_LIMIT, TOOLS, check_arguments, query_result_for_llm
from app.sandbox import QueryResult


def test_the_four_tools_are_declared():
    assert [tool["name"] for tool in TOOLS] == ["list_tables", "describe_table", "run_sql", "final_answer"]


@pytest.mark.parametrize(
    ("name", "args"),
    [
        ("list_tables", {}),
        ("describe_table", {"name": "clubs"}),
        ("run_sql", {"query": "SELECT 1"}),
        ("final_answer", {"status": "answered", "answer": "Two."}),
        ("final_answer", {"status": "answered", "answer": "Two.", "chart_spec": {"type": "table"}}),
    ],
)
def test_valid_arguments_pass(name, args):
    assert check_arguments(name, args) is None


def test_a_null_optional_argument_is_treated_as_absent():
    # Models often send chart_spec: null when they have no chart.
    assert check_arguments("final_answer", {"status": "answered", "answer": "x", "chart_spec": None}) is None


@pytest.mark.parametrize(
    ("name", "args", "mentions"),
    [
        ("describe_table", {}, "name"),
        ("run_sql", {"query": 5}, "query"),
        ("final_answer", {"status": "answered"}, "answer"),
        ("final_answer", {"status": "maybe", "answer": "x"}, "status"),
        ("final_answer", {"status": "answered", "answer": "x", "chart_spec": "bar"}, "chart_spec"),
        ("run_sql", {"query": "SELECT 1", "extra": 1}, "extra"),
        ("drop_everything", {}, "drop_everything"),
    ],
)
def test_bad_arguments_or_unknown_tool_give_a_message_naming_the_problem(name, args, mentions):
    assert mentions in check_arguments(name, args)


def make_result(row_count, truncated=False):
    return QueryResult(
        columns=["n"], column_types=["INTEGER"], rows=[(i,) for i in range(row_count)],
        truncated=truncated, elapsed_ms=1,
    )


def test_query_result_for_llm_is_json_with_columns_and_rows():
    content = json.loads(query_result_for_llm(make_result(2)))
    assert content == {"columns": ["n"], "rows": [[0], [1]], "row_count": 2, "truncated": False}


def test_query_result_for_llm_shows_only_the_first_rows_but_reports_the_count():
    content = json.loads(query_result_for_llm(make_result(LLM_ROW_LIMIT + 5)))
    assert len(content["rows"]) == LLM_ROW_LIMIT
    assert content["row_count"] == LLM_ROW_LIMIT + 5


def test_query_result_for_llm_turns_dates_into_text():
    result = QueryResult(["d"], ["DATE"], [(datetime.date(2020, 1, 2),)], False, 1)
    assert json.loads(query_result_for_llm(result))["rows"] == [["2020-01-02"]]
