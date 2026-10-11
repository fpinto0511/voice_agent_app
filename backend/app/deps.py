"""What routes receive through FastAPI dependencies. Tests replace them with `app.dependency_overrides`."""

from collections.abc import Iterator
from functools import cache
from typing import Annotated

import duckdb
from fastapi import Depends, Request

from app.agent.prompt import build_system_prompt
from app.agent.provider import LLMProvider
from app.catalog import get_catalog
from app.db import new_cursor
from app.elevenlabs import ElevenLabsClient
from app.limits import Limiter
from app.speaker import Speaker


def get_db(request: Request) -> duckdb.DuckDBPyConnection:
    return request.app.state.db  # opened once at startup


def get_cursor(db: Annotated[duckdb.DuckDBPyConnection, Depends(get_db)]) -> Iterator[duckdb.DuckDBPyConnection]:
    cursor = new_cursor(db)
    try:
        yield cursor
    finally:
        cursor.close()


def get_llm(request: Request) -> LLMProvider:
    return request.app.state.llm  # built once at startup by the provider factory


def get_limiter(request: Request) -> Limiter:
    return request.app.state.limiter  # one per app, built in create_app


def get_speaker(request: Request) -> Speaker:
    return request.app.state.speaker  # one per app: it holds the audio cache and the budget


def get_elevenlabs(request: Request) -> ElevenLabsClient:
    return request.app.state.elevenlabs  # one per app, built in create_app


@cache
def get_system_prompt() -> str:
    return build_system_prompt(get_catalog())
