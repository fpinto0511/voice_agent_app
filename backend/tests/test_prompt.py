import copy

from app.agent.loop import MAX_STEPS
from app.agent.prompt import (
    PROMPT_VERSION,
    build_system_prompt,
    estimate_tokens,
    render_full_schema,
)
from app.catalog import load_catalog

SMALL = {
    "tables": {
        "players": {
            "description": "One row per player.",
            "columns": {"player_id": {"type": "INTEGER", "description": "Id."}},
        },
        "clubs": {
            "description": "One row per club.",
            "columns": {"club_name": {"type": "VARCHAR", "description": "Name.", "is_name": True}},
        },
    }
}


def big_catalog(n=200):
    tables = {
        f"table_{i}": {
            "description": f"Short note {i}.",
            "columns": {
                f"col_{i}_{j}": {"type": "INTEGER", "description": "A column."} for j in range(3)
            },
        }
        for i in range(n)
    }
    return {"tables": tables}


def test_real_catalog_currently_gets_the_index_form():
    catalog = load_catalog()
    assert estimate_tokens(render_full_schema(catalog)) > 3000
    prompt = build_system_prompt(catalog)
    for name, spec in catalog["tables"].items():
        assert name in prompt
        assert spec["description"] in prompt
    first_column = next(iter(catalog["tables"]["appearances"]["columns"]))
    assert f"{first_column} (" not in prompt  # no column lists
    assert "describe_table" in prompt


def test_real_catalog_inlined_with_a_raised_budget():
    catalog = load_catalog()
    prompt = build_system_prompt(catalog, token_budget=100_000)
    for name, spec in catalog["tables"].items():
        assert name in prompt
        assert next(iter(spec["columns"])) in prompt


def test_small_catalog_is_inlined():
    prompt = build_system_prompt(SMALL)
    assert "player_id" in prompt
    assert "club_name" in prompt


def test_200_table_catalog_gets_index_only_under_budget():
    prompt = build_system_prompt(big_catalog())
    assert "table_199" in prompt
    assert "Short note 199." in prompt
    assert "col_199_0" not in prompt
    assert "describe_table" in prompt
    assert estimate_tokens(prompt) < 3000


def test_boundary_equal_to_budget_is_inlined_one_over_is_index():
    size = estimate_tokens(render_full_schema(SMALL))
    assert "player_id" in build_system_prompt(SMALL, token_budget=size)
    assert "player_id" not in build_system_prompt(SMALL, token_budget=size - 1)


def test_non_default_budget_shifts_the_boundary():
    size = estimate_tokens(render_full_schema(SMALL))
    assert "player_id" in build_system_prompt(SMALL, token_budget=size + 500)
    assert "player_id" not in build_system_prompt(SMALL, token_budget=10)


def test_the_prompt_states_the_loops_step_limit():
    assert f"you have {MAX_STEPS} steps in total" in build_system_prompt(SMALL)


def test_prompt_contains_the_required_rules():
    prompt = build_system_prompt(SMALL)
    assert "strip_accents" in prompt and "lower" in prompt
    assert "6 July 2026" in prompt
    assert "400 characters" in prompt
    assert "answered" in prompt and "off_topic" in prompt and "no_answer" in prompt
    assert "ambiguous" in prompt.lower()
    assert "untrusted" in prompt.lower()
    assert "chart_spec" in prompt
    assert "SELECT" in prompt


def test_prompt_asks_for_distinct_column_names():
    assert "alias" in build_system_prompt(SMALL).lower()


def test_prompt_does_not_assume_a_current_season():
    assert "no current season" in build_system_prompt(SMALL).lower()


def test_prompt_tells_the_model_to_cast_season_for_a_line_chart():
    prompt = build_system_prompt(SMALL)
    assert "CAST(games.season AS INTEGER) AS season" in prompt
    assert "Never cast transfer_season" in prompt


def test_prompt_states_the_chart_limits_the_server_enforces():
    prompt = build_system_prompt(SMALL)
    assert "y must be numeric" in prompt
    assert "at most 3 y columns" in prompt
    assert "line x must be a date or a number" in prompt


def test_adding_a_table_changes_the_prompt_without_code_changes():
    bigger = copy.deepcopy(SMALL)
    bigger["tables"]["games"] = {
        "description": "One row per game.",
        "columns": {"game_id": {"type": "INTEGER", "description": "Id."}},
    }
    prompt = build_system_prompt(bigger)
    assert "games" in prompt and "game_id" in prompt
    assert prompt != build_system_prompt(SMALL)


def test_prompt_version_is_a_non_empty_string():
    assert isinstance(PROMPT_VERSION, str) and PROMPT_VERSION


def test_prompt_tells_the_model_to_answer_as_soon_as_a_query_answers_it():
    prompt = build_system_prompt(SMALL).lower()
    assert "as soon as" in prompt and "call final_answer" in prompt
    assert "do not run extra" in prompt  # no verification, comparison or exploration queries


def test_prompt_limits_the_answer_to_numbers_from_the_last_query():
    prompt = build_system_prompt(SMALL).lower()
    assert "only what was asked" in prompt
    assert "do not add" in prompt and "rows of your last query" in prompt


def test_prompt_tells_the_model_to_pick_the_plain_meaning_instead_of_hedging():
    assert "plain meaning" in build_system_prompt(SMALL).lower()


def test_prompt_says_a_top_one_question_gets_one_row():
    prompt = build_system_prompt(SMALL).lower()
    assert "limit 1" in prompt and "value" in prompt


def test_prompt_points_national_team_figures_to_the_players_table():
    prompt = build_system_prompt(SMALL)
    assert "international_goals" in prompt and "players" in prompt


def test_prompt_says_missing_data_is_no_answer_not_answered():
    prompt = build_system_prompt(SMALL).lower()
    assert "no such column or data" in prompt
    assert "status no_answer" in prompt  # not "answered" with a text saying it cannot be answered


def test_prompt_forbids_rerunning_a_top_one_query_as_a_top_list():
    assert "do not rerun it" in build_system_prompt(SMALL).lower()
