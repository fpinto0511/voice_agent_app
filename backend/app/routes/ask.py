"""POST /api/ask, contract A (FR-BE-2): run the agent, check the chart, answer in the contract's shape."""

import json
import logging
import time
from typing import Annotated

import duckdb
from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel

from app.agent.loop import AgentResult, ms_since, run_agent
from app.agent.provider import LLMProvider, LLMUnavailable
from app.charts import TABLE, validate_chart_spec
from app.deps import get_cursor, get_limiter, get_llm, get_system_prompt
from app.errors import ApiError
from app.limits import Limiter, client_ip
from app.settings import get_settings

MAX_QUESTION_CHARS = 300  # FR-BE-52

router = APIRouter(prefix="/api")
logger = logging.getLogger(__name__)


class AskRequest(BaseModel):
    question: str


@router.post("/ask")
def ask(
    body: AskRequest,
    request: Request,
    cursor: Annotated[duckdb.DuckDBPyConnection, Depends(get_cursor)],
    llm: Annotated[LLMProvider, Depends(get_llm)],
    system_prompt: Annotated[str, Depends(get_system_prompt)],
    limiter: Annotated[Limiter, Depends(get_limiter)],
) -> dict:
    question = body.question.strip()
    if not 1 <= len(question) <= MAX_QUESTION_CHARS:  # before any upstream call
        raise ApiError("invalid_input", f"The question must be 1 to {MAX_QUESTION_CHARS} characters.")
    limiter.hit("ask", client_ip(request))  # after validation, so a typo burns no quota (FR-ST-21)

    started = time.monotonic()
    try:
        result = run_agent(question, llm, cursor, system_prompt)
    except LLMUnavailable:
        log_ask(question, status="llm_unavailable", total_ms=round(ms_since(started)))
        raise ApiError("llm_unavailable", "The assistant is unavailable right now. Please try again.") from None

    response, chart_fallback = build_response(result)
    log_ask(
        question,
        status=result.status,
        llm_ms=round(result.llm_ms),
        sql_ms=round(result.sql_ms),
        total_ms=round(ms_since(started)),
        steps=result.steps,
        failed_sql=result.failed_sql,
        input_tokens=result.usage.input_tokens,
        output_tokens=result.usage.output_tokens,
        validation_blocked=result.validation_blocked,
        validation_rescued=result.validation_rescued,
        literal_refused=result.literal_refused,
        chart_fallback=chart_fallback,
    )
    return response


def build_response(result: AgentResult) -> tuple[dict, str | None]:
    """The contract's body, and why the chart was replaced (None when it was kept)."""
    if result.status != "answered":  # nothing was queried for the user, so nothing to show
        body = {"sql": None, "rows": [], "truncated": False, "chart_spec": dict(TABLE)}
        return {"status": result.status, "answer": result.answer, **body}, None
    chart_spec, rows, chart_fallback = validate_chart_spec(
        result.chart_spec, result.columns, result.column_types, result.rows
    )
    body = {
        "status": "answered",
        "answer": result.answer,
        "sql": result.sql,
        "rows": [dict(zip(result.columns, row, strict=True)) for row in rows],
        "truncated": result.truncated,
        "chart_spec": chart_spec,
    }
    return body, chart_fallback


def log_ask(question: str, **fields) -> None:
    """One JSON line per ask (NFR-BE-11). The question is user text, so it is logged only on request."""
    if get_settings().LOG_QUESTIONS:
        fields["question"] = question
    logger.info(json.dumps({"event": "ask", **fields}))
