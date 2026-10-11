"""The only way model-written SQL reaches DuckDB (FR-BE-30..33, NFR-BE-5).

Layers: the parsed-statement check below, then the connection itself (read-only, external
access off, config locked; see db.open_database). Either one alone would stop a write.
"""

import json
import math
import threading
import time
from collections.abc import Container
from dataclasses import dataclass

import duckdb

MAX_ROWS = 1000
TIMEOUT_S = 5.0


@dataclass(frozen=True)
class QueryResult:
    columns: list[str]
    column_types: list[str]
    rows: list[tuple]
    truncated: bool
    elapsed_ms: int


class SandboxError(Exception):
    """kind: rejected (not a single SELECT), error (DuckDB failed; message is its text), timeout."""

    def __init__(self, kind: str, message: str):
        super().__init__(message)
        self.kind = kind
        self.message = message


def _check_single_select(cursor: duckdb.DuckDBPyConnection, sql: str) -> None:
    # Checking parsed statements, not the text, so comments and quoting cannot hide anything.
    statements = cursor.extract_statements(sql)
    if len(statements) != 1:
        raise SandboxError("rejected", "Send exactly one SELECT statement.")
    statement = statements[0]
    if statement.type != duckdb.StatementType.SELECT:
        raise SandboxError("rejected", "Only SELECT queries are allowed.")
    # DuckDB rewrites `PRAGMA x` into `SELECT * FROM pragma_x()`, so it parses as a SELECT.
    # Best effort only: other spellings (`SELECT name FROM pragma_table_info(...)`) still run. They return
    # read-only metadata; the real defences are the read-only connection and external access being off.
    if statement.query.lstrip().lower().startswith("select * from pragma_"):
        raise SandboxError("rejected", "PRAGMA is not allowed.")


def reads_a_table(cursor: duckdb.DuckDBPyConnection, sql: str, tables: Container[str]) -> bool:
    """Whether `sql` selects from at least one of `tables` (the data tables, not a CTE name or range()).

    Reads DuckDB's parse tree, not the plan: the plan of `SELECT count(*) FROM games` has no scan at all,
    because DuckDB answers it from metadata. A literal such as `SELECT 21.7` has no table in the tree.
    """
    tree = json.loads(cursor.execute("SELECT json_serialize_sql(?)", [sql]).fetchone()[0])
    if tree.get("error"):
        return True  # the serializer cannot read this query: cannot tell, so do not refuse it
    return any(name in tables for name in _base_tables(tree))


def _base_tables(node) -> list[str]:
    if isinstance(node, dict):
        found = [node["table_name"]] if node.get("type") == "BASE_TABLE" else []
        return found + [name for value in node.values() for name in _base_tables(value)]
    if isinstance(node, list):
        return [name for value in node for name in _base_tables(value)]
    return []


def distinct_names(names: list[str]) -> list[str]:
    """Number repeated column names (name, name_2, name_3) so a row can be keyed by column without losing a value."""
    taken: set[str] = set()
    result = []
    for name in names:
        candidate, number = name, 1
        while candidate in taken:  # also skips a name_2 the query already chose itself
            number += 1
            candidate = f"{name}_{number}"
        taken.add(candidate)
        result.append(candidate)
    return result


def _finite(value):
    """NaN and infinity have no JSON form, so they become null for the model, the chart check and the API alike."""
    return None if isinstance(value, float) and not math.isfinite(value) else value


def run_query(
    cursor: duckdb.DuckDBPyConnection,
    sql: str,
    max_rows: int = MAX_ROWS,
    timeout_s: float = TIMEOUT_S,
) -> QueryResult:
    started = time.monotonic()
    timer = threading.Timer(timeout_s, cursor.interrupt)
    timer.start()
    try:
        _check_single_select(cursor, sql)
        cursor.execute(sql)
        columns = distinct_names([column[0] for column in cursor.description])
        column_types = [str(column[1]) for column in cursor.description]
        rows = cursor.fetchmany(max_rows + 1)  # one extra row tells us whether we cut anything
    except duckdb.InterruptException:
        raise SandboxError("timeout", f"The query took longer than {timeout_s:g} seconds.") from None
    except duckdb.Error as error:
        raise SandboxError("error", str(error)) from None
    finally:
        timer.cancel()
    return QueryResult(
        columns=columns,
        column_types=column_types,
        rows=[tuple(map(_finite, row)) for row in rows[:max_rows]],
        truncated=len(rows) > max_rows,
        elapsed_ms=int((time.monotonic() - started) * 1000),
    )
