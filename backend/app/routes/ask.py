"""POST /api/ask, contract A (FR-BE-2): run the agent, check the chart, answer in the contract's shape."""

import asyncio
import json
import logging
import threading
import time
from collections.abc import AsyncIterator, Callable
from typing import Annotated

import duckdb
from fastapi import APIRouter, Depends, Request
from fastapi.encoders import jsonable_encoder
from fastapi.responses import StreamingResponse
from pydantic import BaseModel

from app.agent.loop import AgentResult, ms_since, run_agent
from app.agent.provider import LLMProvider, LLMUnavailable
from app.charts import TABLE, validate_chart_spec
from app.db import new_cursor
from app.deps import get_cursor, get_db, get_limiter, get_llm, get_system_prompt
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
    db: Annotated[duckdb.DuckDBPyConnection, Depends(get_db)],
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
    if "text/event-stream" in request.headers.get("accept", ""):  # contract B
        return StreamingResponse(
            event_stream(question, llm, db, system_prompt, started),
            media_type="text/event-stream",
            headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},  # no proxy may hold events back
        )
    response, _ = answer_question(question, llm, cursor, system_prompt, started)
    return response


class ClientDisconnected(Exception):
    """The stream was closed before the agent finished; there is nobody to send a result to."""


def answer_question(
    question: str,
    llm: LLMProvider,
    cursor: duckdb.DuckDBPyConnection,
    system_prompt: str,
    started: float,
    on_progress: Callable[[str, int], None] = lambda stage, step: None,
    should_stop: Callable[[], bool] = lambda: False,
) -> tuple[dict, dict]:
    """Run the agent for both forms of /ask: the contract body, and the timings only the stream sends."""
    try:
        result = run_agent(question, llm, cursor, system_prompt, on_progress=on_progress, should_stop=should_stop)
    except LLMUnavailable:
        log_ask(question, status="llm_unavailable", total_ms=round(ms_since(started)))
        raise ApiError("llm_unavailable", "The assistant is unavailable right now. Please try again.") from None

    if should_stop():  # the client left: the result is a half-finished run, not a real no_answer
        log_ask(question, status="client_disconnected", steps=result.steps, total_ms=round(ms_since(started)))
        raise ClientDisconnected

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
    # int() rounds down, so llm_ms + sql_ms can never exceed total_ms through rounding.
    timings = {"llm_ms": int(result.llm_ms), "sql_ms": int(result.sql_ms), "total_ms": int(ms_since(started))}
    return response, timings


def sse(event: str, data: dict) -> str:
    # Rows hold what DuckDB returns (Decimal, date); encode them as the plain JSON response does.
    return f"event: {event}\ndata: {json.dumps(jsonable_encoder(data))}\n\n"


async def event_stream(
    question: str, llm: LLMProvider, db: duckdb.DuckDBPyConnection, system_prompt: str, started: float
) -> AsyncIterator[str]:
    """Contract B: the agent runs in a worker thread and puts events on a queue; this generator sends them.

    The first event is queued before the first LLM call, so the response is open right away. When the client
    disconnects, Starlette cancels this generator; `finally` then sets `stop`, and the loop quits before its next
    LLM call. The call already in flight cannot be interrupted, so it finishes and its reply is dropped.
    """
    loop = asyncio.get_running_loop()
    queue: asyncio.Queue[tuple[str, dict]] = asyncio.Queue()
    stop = threading.Event()

    def emit(event: str, data: dict) -> None:  # called from the worker thread
        loop.call_soon_threadsafe(queue.put_nowait, (event, data))

    def work() -> None:
        cursor = new_cursor(db)
        try:
            response, timings = answer_question(
                question,
                llm,
                cursor,
                system_prompt,
                started,
                on_progress=lambda stage, step: emit("progress", {"stage": stage, "step": step}),
                should_stop=stop.is_set,
            )
            emit("result", {**response, "timings": timings})
        except ClientDisconnected:
            pass
        except ApiError as error:
            emit("error", {"code": error.code, "message": error.message})
        except Exception:
            logger.exception("ask stream failed")  # the details stay in the log, not on the wire
            emit("error", {"code": "internal_error", "message": "Something went wrong. Please try again."})
        finally:
            cursor.close()

    loop.run_in_executor(None, work)
    try:
        while True:
            event, data = await queue.get()
            yield sse(event, data)
            if event != "progress":  # result or error: the one terminal event
                return
    finally:
        stop.set()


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
