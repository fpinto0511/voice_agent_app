import json

import pytest

from app.agent.lookup import KINDS
from app.agent.loop import run_agent
from app.agent.prompt import PROMPT_VERSION, build_system_prompt
from app.agent.providers.gemini import to_declaration
from app.agent.tools import TOOLS, check_arguments
from tests.fakes import FakeLLM, football_cursor, tool_reply

TABLE = {"type": "table"}


@pytest.fixture
def cursor():
    return football_cursor()


def tool(name):
    return next(t for t in TOOLS if t["name"] == name)


def test_find_entity_is_a_tool_with_a_text_and_an_optional_kind():
    spec = tool("find_entity")
    assert spec["required"] == ["text"]
    assert spec["parameters"]["text"]["type"] == "string"
    assert spec["parameters"]["kind"]["enum"] == list(KINDS)


def test_the_gemini_declaration_carries_the_kind_values():
    declaration = to_declaration(tool("find_entity"))
    assert declaration["parameters"]["properties"]["kind"]["enum"] == list(KINDS)
    assert declaration["parameters"]["required"] == ["text"]


def test_a_well_formed_call_passes():
    assert check_arguments("find_entity", {"text": "super lig"}) is None
    assert check_arguments("find_entity", {"text": "super lig", "kind": "competition"}) is None
    assert check_arguments("find_entity", {"text": "x", "kind": None}) is None  # null for an optional argument


def test_text_is_required():
    assert "text" in check_arguments("find_entity", {"kind": "club"})


def test_an_unknown_kind_is_refused_and_the_values_are_listed():
    message = check_arguments("find_entity", {"text": "x", "kind": "referee"})
    assert "kind must be one of" in message and "competition" in message


def test_an_extra_argument_is_refused():
    assert "no argument 'limit'" in check_arguments("find_entity", {"text": "x", "limit": "3"})


def test_the_status_check_keeps_its_message():
    assert check_arguments("final_answer", {"status": "maybe", "answer": "x"}) == "status must be one of: answered, no_answer, off_topic."


def player_count(cursor):
    return cursor.execute("SELECT count(*) FROM players").fetchone()[0]


def lookup_then_answer(count):
    return [
        tool_reply("find_entity", text="super lig", kind="competition"),
        tool_reply("run_sql", query="SELECT count(*) AS players FROM players"),
        tool_reply("final_answer", status="answered", answer=f"There are {count} players.", chart_spec=TABLE),
    ]


def test_the_loop_returns_the_matches_to_the_model_and_counts_one_step(cursor):
    llm = FakeLLM(lookup_then_answer(player_count(cursor)))
    result = run_agent("How many players?", llm, cursor)
    assert result.status == "answered" and result.steps == 3
    tool_message = llm.received[1][-1]
    assert tool_message["role"] == "tool" and tool_message["name"] == "find_entity"
    matches = json.loads(tool_message["content"])["matches"]
    assert matches[0]["id"] == "TR1" and matches[0]["name"] == "super-lig"


def test_a_lookup_is_reported_as_reading_schema(cursor):
    stages = []
    run_agent("q", FakeLLM(lookup_then_answer(player_count(cursor))), cursor, on_progress=lambda stage, step: stages.append(stage))
    assert stages == ["thinking", "reading_schema", "thinking", "running_query", "thinking", "writing_answer"]


def test_a_bad_kind_goes_back_to_the_model_as_an_error_and_runs_no_lookup(cursor):
    llm = FakeLLM([
        tool_reply("find_entity", text="x", kind="referee"),
        tool_reply("final_answer", status="no_answer", answer="No.", chart_spec=TABLE),
    ])
    run_agent("q", llm, cursor)
    assert "kind must be one of" in json.loads(llm.received[1][-1]["content"])["error"]


def test_nothing_to_match_is_an_empty_list_not_an_error(cursor):
    llm = FakeLLM([
        tool_reply("find_entity", text="  "),
        tool_reply("final_answer", status="no_answer", answer="No.", chart_spec=TABLE),
    ])
    run_agent("q", llm, cursor)
    assert json.loads(llm.received[1][-1]["content"]) == {"matches": []}


def test_the_prompt_tells_the_model_to_use_find_entity_only_when_a_plain_query_would_be_a_guess():
    prompt = build_system_prompt({"tables": {}}).lower()
    assert "find_entity" in prompt
    assert "only when" in prompt and "returned no rows" in prompt
    assert "directly" in prompt  # a name the model is sure of is queried directly


def test_the_prompt_explains_the_scores_and_what_to_do_when_nothing_fits():
    prompt = build_system_prompt({"tables": {}}).lower()
    assert "score" in prompt and "guess" in prompt
    assert "could not find" in prompt


def test_the_prompt_tells_the_model_to_name_the_options_when_matches_are_ambiguous():
    prompt = build_system_prompt({"tables": {}}).lower()
    assert "several close matches" in prompt and "ambiguous" in prompt
    assert "detail" in prompt and "ask again" in prompt


def test_the_prompt_asks_for_a_kind_so_the_result_is_not_mixed():
    assert "always give kind" in build_system_prompt({"tables": {}}).lower()


def test_prompt_version_is_9():
    assert PROMPT_VERSION == "9"


def test_the_loop_passes_kind_to_the_search(cursor):
    llm = FakeLLM([
        tool_reply("find_entity", text="madrid", kind="competition"),
        tool_reply("final_answer", status="no_answer", answer="No.", chart_spec=TABLE),
    ])
    run_agent("q", llm, cursor)
    matches = json.loads(llm.received[1][-1]["content"])["matches"]
    assert {m["kind"] for m in matches} <= {"competition"}  # without kind the clubs and players would be here too
