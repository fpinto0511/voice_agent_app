"""The agent loop (FR-BE-10..14, 18): ask the LLM, run the tool it picks, feed the result back, repeat."""

import json
import logging
import time
from collections.abc import Callable
from dataclasses import dataclass, field

import duckdb

from app import catalog
from app.agent.lookup import find_entities
from app.agent.provider import LLMProvider, ToolCall
from app.agent.tools import TOOLS, check_arguments, query_result_for_llm
from app.agent.validate import MAX_ANSWER_CHARS, check_length, unmatched_numbers
from app.sandbox import MAX_ROWS, QueryResult, SandboxError, reads_a_table, run_query

logger = logging.getLogger(__name__)

MAX_STEPS = 6  # LLM calls per question
MAX_FAILED_SQL = 3
NO_ANSWER_MESSAGE = "Sorry, I could not work out an answer to that. Try asking it in a different way."
USE_A_TOOL = "Reply with a tool call only. When you are done, call final_answer."
NEEDS_A_QUERY = (
    "An answered final_answer needs data: call run_sql first and answer from its rows, "
    "or use status no_answer if the data cannot answer the question."
)
# A literal such as `SELECT 21.7 AS pct` passes the number check trivially (FR-BE-60) and proves nothing.
READS_NO_TABLE = (
    "Your last query did not read any of the data tables, so its numbers are not taken from the data. "
    "Write a query over the tables that computes the answer, run it with run_sql, then call final_answer."
)


@dataclass
class Usage:
    input_tokens: int = 0
    output_tokens: int = 0


@dataclass
class AgentResult:
    status: str
    answer: str
    sql: str | None = None
    rows: list[tuple] = field(default_factory=list)
    columns: list[str] = field(default_factory=list)  # of the answering query: the API names the row values and checks the chart with them
    column_types: list[str] = field(default_factory=list)
    truncated: bool = False
    chart_spec: dict | None = None
    steps: int = 0
    failed_sql: int = 0
    llm_ms: float = 0  # time spent waiting for the LLM, summed over all calls
    sql_ms: float = 0  # time spent in run_sql, failed queries included
    usage: Usage = field(default_factory=Usage)
    validation_blocked: int = 0  # answers the validation refused (FR-BE-16, FR-BE-60)
    validation_rescued: int = 0  # answers that passed after a refusal
    tools_used: list[str] = field(default_factory=list)  # the tool of every call, in order, for the eval report
    refused_answers: list[str] = field(default_factory=list)  # their text, for the eval's false-alarm count
    literal_refused: int = 0  # final answers refused because the last query read no data table


def validation_problem(answer: str, rows: list[tuple], question: str) -> str | None:
    """What to tell the model when its answer breaks a rule; None when the answer is fine."""
    problems = []
    if not check_length(answer):
        problems.append(f"Your answer is {len(answer)} characters; the limit is {MAX_ANSWER_CHARS}. Shorten it.")
    unmatched = unmatched_numbers(answer, rows, question)
    if unmatched:
        problems.append(
            f"These numbers in your answer are not in the rows: {', '.join(unmatched)}. "
            "Use only numbers from the rows."
        )
    return " ".join(problems) or None


def stage_for(call: ToolCall, failed_sql: int) -> str:
    if call.name == "run_sql":
        return "retrying_query" if failed_sql else "running_query"
    if call.name == "final_answer":
        return "writing_answer"
    return "reading_schema"  # list_tables, describe_table, find_entity


def ms_since(started: float) -> float:
    return (time.monotonic() - started) * 1000


def run_agent(
    question: str,
    provider: LLMProvider,
    cursor: duckdb.DuckDBPyConnection,
    system_prompt: str = "",
    max_steps: int = MAX_STEPS,
    max_failed_sql: int = MAX_FAILED_SQL,
    max_rows: int = MAX_ROWS,
    on_progress: Callable[[str, int], None] = lambda stage, step: None,
    should_stop: Callable[[], bool] = lambda: False,
) -> AgentResult:
    """`on_progress(stage, step)` tells a streaming caller what the loop is doing (FR-ST-22);
    `should_stop()` is checked before each LLM call, so a closed connection ends the loop (FR-ST-24)."""
    messages = [{"role": "system", "content": system_prompt}] if system_prompt else []
    messages.append({"role": "user", "content": question})
    result = AgentResult(status="no_answer", answer=NO_ANSWER_MESSAGE)
    last_success: tuple[str, QueryResult] | None = None  # FR-BE-18: sql and rows come only from here

    while result.steps < max_steps and not should_stop():
        on_progress("thinking", result.steps + 1)
        started = time.monotonic()
        reply = provider.generate(messages, TOOLS)
        result.llm_ms += ms_since(started)
        result.steps += 1
        result.usage.input_tokens += reply.input_tokens
        result.usage.output_tokens += reply.output_tokens
        messages.append({"role": "assistant", "content": reply.text, "tool_call": reply.tool_call})

        call = reply.tool_call
        if call is None:
            messages.append({"role": "user", "content": USE_A_TOOL})
            continue
        result.tools_used.append(call.name)

        error = check_arguments(call.name, call.args)
        if error is None:
            on_progress(stage_for(call, result.failed_sql), result.steps)
        if error is None and call.name == "final_answer":
            if call.args["status"] != "answered":
                result.status, result.answer = call.args["status"], call.args["answer"]
                return result
            if last_success is None:
                error = NEEDS_A_QUERY
            elif not reads_a_table(cursor, last_success[0], catalog.get_catalog()["tables"]):
                error = READS_NO_TABLE
                result.literal_refused += 1
            else:
                sql, query = last_success
                problem = validation_problem(call.args["answer"], query.rows, question)
                if problem is None:
                    result.status, result.answer = "answered", call.args["answer"]
                    result.sql, result.rows, result.truncated = sql, query.rows, query.truncated
                    result.columns, result.column_types = query.columns, query.column_types
                    result.chart_spec = call.args.get("chart_spec")
                    result.validation_rescued = result.validation_blocked  # 1 if the retry worked
                    return result
                result.validation_blocked += 1
                result.refused_answers.append(call.args["answer"])
                logger.warning("answer refused (%d): %s", result.validation_blocked, problem)
                if result.validation_blocked > 1:  # one retry in total, shared by both checks
                    return result
                error = problem

        if error is not None:
            content = json.dumps({"error": error})
        elif call.name == "run_sql":
            started = time.monotonic()
            try:
                query = run_query(cursor, call.args["query"], max_rows=max_rows)
            except SandboxError as failure:
                result.failed_sql += 1
                content = json.dumps({"error": failure.message})
                if result.failed_sql >= max_failed_sql:
                    return result
            else:
                last_success = (call.args["query"], query)
                content = query_result_for_llm(query)
            finally:
                result.sql_ms += ms_since(started)
        elif call.name == "find_entity":
            content = json.dumps({"matches": find_entities(cursor, call.args["text"], call.args.get("kind"))})
        elif call.name == "list_tables":
            content = json.dumps(catalog.list_tables())
        else:  # describe_table
            content = json.dumps(catalog.describe_table(call.args["name"]))

        messages.append({"role": "tool", "tool_call_id": call.id, "name": call.name, "content": content})

    return result
