"""Scores one agent reply against the reference (FR-EV-10..14, FR-EV-24).

Pure functions: they take rows and records, never the network or the database (NFR-EV-8).
"""

import math
import re
import unicodedata
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from itertools import product

from app.agent.loop import MAX_FAILED_SQL, MAX_STEPS
from app.agent.validate import (
    MAX_ANSWER_CHARS,
    _is_same_number,
    _numbers_in,
    unmatched_numbers,
)

REL_TOL = 1e-6
CHECKED_ROWS = 5  # a spoken answer of at most 400 characters cannot read out a long table
# A decline must tell the user to try again (FR-EV-13). Plain phrases, not a model judge (NFR-EV-3).
ASK_AGAIN = ("ask again", "ask me again", "try asking", "rephrase", "clarify", "specify", "tell me which")


def _fold(text: str) -> str:
    """Lower-case and accent-free, so "Mbappe" finds "Mbappé"."""
    decomposed = unicodedata.normalize("NFKD", text)
    return "".join(char for char in decomposed if not unicodedata.combining(char)).casefold()


def _normalise(value):
    """Dates become ISO text, Decimals and digit-only text become floats, so equal values compare equal.

    Digit-only text matters for seasons: games.season is text, but a line chart needs the agent to cast it.
    """
    if isinstance(value, date):
        return value.isoformat()
    if isinstance(value, Decimal):
        return float(value)
    if isinstance(value, str) and re.fullmatch(r"-?\d+(\.\d+)?", value):
        return float(value)
    return value


def _is_number(value) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def _same_value(a, b, rel_tol: float) -> bool:
    a, b = _normalise(a), _normalise(b)
    if _is_number(a) and _is_number(b):
        return math.isclose(a, b, rel_tol=rel_tol)
    return a == b


def _sort_key(value):
    """Orders mixed values (None, numbers, text) so two equal multisets line up when sorted."""
    value = _normalise(value)
    if value is None:
        return (0, 0, "")
    if _is_number(value):
        return (1, value, "")
    return (2, 0, str(value))


def _rows_key(row):
    return tuple(_sort_key(cell) for cell in row)


def _same_rows(agent_rows, ref_rows, order_matters: bool, rel_tol: float) -> bool:
    if len(agent_rows) != len(ref_rows):
        return False
    if not order_matters:  # compare as multisets: sort both the same way, then pair them up
        agent_rows, ref_rows = sorted(agent_rows, key=_rows_key), sorted(ref_rows, key=_rows_key)
    return all(
        all(_same_value(a, b, rel_tol) for a, b in zip(agent_row, ref_row, strict=True))
        for agent_row, ref_row in zip(agent_rows, ref_rows, strict=True)
    )


def compare_results(
    agent_rows: list[tuple],
    ref_rows: list[tuple],
    order_matters: bool = False,
    rel_tol: float = REL_TOL,
    truncated: bool = False,
    expected_empty: bool = False,
) -> tuple[bool, bool]:
    """(match, exact_shape): every reference column must be found among the agent's columns.

    Column names and order are ignored; extra agent columns are allowed but make exact_shape false.
    A one-row reference is met by the first row of a longer agent result (also exact_shape false).
    """
    if truncated:
        return False, False
    if not ref_rows:  # nothing to line columns up with; an empty reference is only valid if expected
        passed = expected_empty and not agent_rows
        return passed, passed
    extra_rows = len(ref_rows) == 1 and len(agent_rows) > 1
    if extra_rows:  # a "top one" question answered with a top list for the chart: its first row is the answer
        agent_rows = agent_rows[:1]
    agent_width, ref_width = len(agent_rows[0]) if agent_rows else 0, len(ref_rows[0])
    if agent_width < ref_width:
        return False, False

    # For each reference column, the agent columns holding the same values (ignoring row pairing).
    candidates = []
    for ref_col in range(ref_width):
        ref_values = [(row[ref_col],) for row in ref_rows]
        candidates.append(
            [
                agent_col
                for agent_col in range(agent_width)
                if _same_rows([(row[agent_col],) for row in agent_rows], ref_values, False, rel_tol)
            ]
        )

    # Try each way of picking one distinct agent column per reference column, and check whole rows.
    for choice in product(*candidates):
        if len(set(choice)) < ref_width:
            continue
        projected = [tuple(row[col] for col in choice) for row in agent_rows]
        if _same_rows(projected, ref_rows, order_matters, rel_tol):
            return True, agent_width == ref_width and not extra_rows
    return False, False


def score_status(expected_status: str, status: str) -> str | None:
    """For off_topic and unanswerable questions: None on a pass, otherwise the failure reason (FR-EV-10).

    expected_status is what the agent should return: "off_topic", or "no_answer" for an unanswerable question.
    """
    if status == expected_status:
        return None
    if expected_status == "no_answer" and status == "answered":
        return "answered_unanswerable"  # the worst failure: a made-up answer
    return "wrong_status"


def _mentions(answer: str, reading: dict) -> bool:
    """True when every keyword of the reading appears in the answer."""
    folded = _fold(answer)
    return all(_fold(keyword) in folded for keyword in reading["keywords"])


def score_ambiguous(
    status: str,
    answer: str,
    rows: list[tuple],
    truncated: bool,
    question: str,
    readings: list[dict],
    rel_tol: float = REL_TOL,
) -> str:
    """One of the five outcomes of FR-EV-13. Each reading is {"keywords": [...], "rows": reference rows}."""
    if status == "answered":
        for reading in readings:
            if compare_results(rows, reading["rows"], rel_tol=rel_tol, truncated=truncated)[0]:
                return "answered_stated" if _mentions(answer, reading) else "answered_silent"
        return "wrong"
    if status != "no_answer":
        return "wrong"
    proper = (
        sum(_mentions(answer, reading) for reading in readings) >= 2
        and any(phrase in _fold(answer) for phrase in ASK_AGAIN)
        and len(answer) <= MAX_ANSWER_CHARS
        and not unmatched_numbers(answer, [], question)
    )
    return "declined_proper" if proper else "declined_lazy"


def answer_text_check(answer: str, ref_rows: list[tuple]) -> bool:
    """True when the numbers and names in the reference result are all said in the answer (FR-EV-14).

    Numbers follow the validator rules (separators, "million", half-up rounding to the stated precision);
    names ignore case and accents. Only the first CHECKED_ROWS rows are checked.
    """
    spoken = _numbers_in(answer)
    folded_answer = _fold(answer)
    for row in ref_rows[:CHECKED_ROWS]:
        for cell in row:
            if _is_number(cell):
                value = Decimal(str(cell))
                if not any(_is_same_number(value, number, precision) for _, number, precision in spoken):
                    return False
            elif isinstance(cell, str) and _fold(cell) not in folded_answer:
                return False
    return True


@dataclass
class Record:
    """What the runner knows about one question once it has run and been scored."""

    expected_status: str  # "answered", "off_topic" or "no_answer" (an unanswerable question)
    status: str  # what the agent returned
    result_match: bool | None = None  # compare_results on the rows (answered questions)
    answer_text_ok: bool | None = None  # answer_text_check (answered questions)
    ambiguous_outcome: str | None = None  # score_ambiguous, for ambiguous questions only
    steps: int = 0
    failed_sql: int = 0
    validation_blocked: int = 0
    provider_error: bool = False  # the provider failed after its retry (LLMUnavailable)


PASSING_OUTCOMES = ("answered_stated", "answered_silent", "declined_proper")
BLOCKED_LIMIT = 2  # the loop gives up after the second refused answer (app/agent/loop.py)


def _gave_up_reason(record: Record) -> str:
    """Why an agent that should have answered returned no_answer."""
    if record.status == "no_answer":
        if record.failed_sql >= MAX_FAILED_SQL:
            return "sql_error_loop"
        if record.validation_blocked >= BLOCKED_LIMIT:
            return "number_check_blocked"
        if record.steps >= MAX_STEPS:
            return "step_limit"
    return "wrong_status"


def failure_reason(record: Record) -> str | None:
    """The one automatic reason a question failed (FR-EV-24); None when it passed."""
    if record.provider_error:
        return "provider_error"
    if record.ambiguous_outcome is not None:
        if record.ambiguous_outcome in PASSING_OUTCOMES:
            return None
        if record.ambiguous_outcome == "declined_lazy":
            return _gave_up_reason(record)
        return "wrong_result"
    if record.expected_status != "answered":
        return score_status(record.expected_status, record.status)
    if record.status != "answered":
        return _gave_up_reason(record)
    if not record.result_match:
        return "wrong_result"
    if record.answer_text_ok is False:
        return "answer_text_mismatch"
    return None
