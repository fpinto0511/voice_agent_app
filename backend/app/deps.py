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


@cache
def get_system_prompt() -> str:
    return build_system_prompt(get_catalog())
