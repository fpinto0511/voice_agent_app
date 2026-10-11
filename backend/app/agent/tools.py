"""The five tools the LLM may call (FR-BE-11), and the checks on how it calls them.

list_tables and describe_table are app.catalog functions, find_entity is app.agent.lookup.find_entities and
run_sql is app.sandbox.run_query; the loop calls them. final_answer is handled by the loop because it ends the run.
"""

import json

from app.agent.lookup import KINDS
from app.charts import CHART_TYPES
from app.sandbox import QueryResult

STATUSES = ("answered", "no_answer", "off_topic")
LLM_ROW_LIMIT = 50  # the LLM sees this many rows; the full result still goes to the user

# The shape docs/api-contract.md fixes and charts.validate_chart_spec checks. Declared in full: left as a bare
# object, the model guesses its keys and the server replaces the chart with a table.
CHART_SPEC = {
    "type": "object",
    "description": "How to draw the rows of your last run_sql query. Use only column names that query returned.",
    "properties": {
        "type": {
            "type": "string",
            "enum": list(CHART_TYPES),
            "description": "bar compares categories, line shows change over time, "
            "value is one row with one number, table otherwise.",
        },
        "x": {
            "type": "string",
            "description": "Column for the x axis. Required for bar (a text column) and line (a date or number column).",
        },
        "y": {
            "type": "array",
            "items": {"type": "string"},
            "description": "Numeric column names to plot: exactly one for value, one to three for bar and line.",
        },
        "series": {
            "type": "string",
            "description": "Optional text column that splits long-format rows into several lines or bars. Bar and line only.",
        },
        "title": {
            "type": "string",
            "description": "Short title, at most 80 characters. For value it is the label of the number.",
        },
    },
    "required": ["type"],
}

# "type" and "required" use JSON Schema words; adapters hand these to the provider SDK.
TOOLS = [
    {
        "name": "list_tables",
        "description": "List every table with a one-line summary.",
        "parameters": {},
        "required": [],
    },
    {
        "name": "describe_table",
        "description": "Columns, types and descriptions of one table.",
        "parameters": {"name": {"type": "string"}},
        "required": ["name"],
    },
    {
        "name": "find_entity",
        "description": "Find the player, club, league or national team a name refers to. Tolerates misspellings, "
        "missing accents and part of a name. Returns the closest matches with their id, exact spelling and a detail "
        "that tells same-named rows apart.",
        "parameters": {
            "text": {"type": "string"},
            "kind": {"type": "string", "enum": list(KINDS)},
        },
        "required": ["text"],
    },
    {
        "name": "run_sql",
        "description": "Run one read-only DuckDB SELECT. Returns the rows, or the error text so you can fix the query.",
        "parameters": {"query": {"type": "string"}},
        "required": ["query"],
    },
    {
        "name": "final_answer",
        "description": "Finish. Use status answered only after a run_sql whose rows support the answer.",
        "parameters": {
            "status": {"type": "string", "enum": list(STATUSES)},
            "answer": {"type": "string"},
            "chart_spec": CHART_SPEC,
        },
        "required": ["status", "answer"],
    },
]


def check_arguments(name: str, args: dict | None) -> str | None:
    """None when the call is well formed, otherwise a message the LLM can act on."""
    # Providers may send no arguments at all, or null for an optional one (chart_spec: null).
    args = {key: value for key, value in (args or {}).items() if value is not None}
    tool = next((tool for tool in TOOLS if tool["name"] == name), None)
    if tool is None:
        return f"Unknown tool '{name}'. Use one of: {', '.join(t['name'] for t in TOOLS)}."
    for key in args:
        if key not in tool["parameters"]:
            return f"{name} has no argument '{key}'."
    for key in tool["required"]:
        if key not in args:
            return f"{name} needs the argument '{key}'."
    for key, value in args.items():
        spec = tool["parameters"][key]
        if not isinstance(value, dict if spec["type"] == "object" else str):
            return f"Argument '{key}' of {name} must be of type {spec['type']}."
        if "enum" in spec and value not in spec["enum"]:
            return f"{key} must be one of: {', '.join(spec['enum'])}."
    return None


def query_result_for_llm(result: QueryResult) -> str:
    return json.dumps(
        {
            "columns": result.columns,
            "rows": result.rows[:LLM_ROW_LIMIT],
            "row_count": len(result.rows),
            "truncated": result.truncated,
        },
        default=str,  # dates and decimals
    )
