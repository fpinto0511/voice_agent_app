import datetime
import json

import pytest

from app.agent.tools import LLM_ROW_LIMIT, TOOLS, check_arguments, query_result_for_llm
from app.charts import CHART_TYPES
from app.sandbox import QueryResult


def test_the_five_tools_are_declared():
    names = ["list_tables", "describe_table", "find_entity", "run_sql", "final_answer"]
    assert [tool["name"] for tool in TOOLS] == names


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


def chart_spec_declaration():
    final_answer = next(tool for tool in TOOLS if tool["name"] == "final_answer")
    return final_answer["parameters"]["chart_spec"]


def test_chart_spec_declares_the_fields_the_server_checks_so_the_model_does_not_guess():
    declaration = chart_spec_declaration()
    assert declaration["type"] == "object"
    assert set(declaration["properties"]) == {"type", "x", "y", "series", "title"}
    assert declaration["required"] == ["type"]


def test_chart_spec_type_is_limited_to_the_chart_types_the_server_accepts():
    declared = chart_spec_declaration()["properties"]["type"]
    assert declared["type"] == "string"
    assert declared["enum"] == list(CHART_TYPES)
    assert set(CHART_TYPES) == {"bar", "line", "value", "table"}


def test_chart_spec_y_is_a_list_of_column_names_and_the_rest_are_strings():
    properties = chart_spec_declaration()["properties"]
    assert properties["y"]["type"] == "array"
    assert properties["y"]["items"] == {"type": "string"}
    assert all(properties[name]["type"] == "string" for name in ("type", "x", "series", "title"))


def test_every_chart_spec_field_has_a_description_for_the_model():
    for name, spec in chart_spec_declaration()["properties"].items():
        assert spec.get("description"), name


def test_a_chart_spec_in_the_declared_shape_passes_the_argument_check():
    chart = {"type": "bar", "x": "name", "y": ["goals"], "title": "Goals"}
    assert check_arguments("final_answer", {"status": "answered", "answer": "x", "chart_spec": chart}) is None
