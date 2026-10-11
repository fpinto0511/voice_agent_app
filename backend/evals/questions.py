"""Loads and checks the eval question file (FR-EV-1..5, FR-EV-7)."""

import re
from pathlib import Path

import yaml

QUESTIONS_PATH = Path(__file__).parent / "questions.yaml"

TYPES = ("simple", "join", "aggregate", "ambiguous", "off_topic", "unanswerable")
SPLITS = ("tuning", "holdout")
MIN_PER_TYPE = {"simple": 8, "join": 8, "aggregate": 8, "ambiguous": 6, "off_topic": 4, "unanswerable": 4}
EXPECTED_STATUS = {"off_topic": "off_topic", "unanswerable": "no_answer"}  # every other type is "answered"
REQUIRED = ("id", "question", "type", "split", "expected_status")
COUNT_RANGE = (50, 60)
HOLDOUT_RANGE = (13, 17)
# FR-BE-45, plus any wording tied to a moment after the snapshot ("next match", "last game").
CURRENT_SEASON = re.compile(
    r"\b(current|this|last|latest) season\b|\bcurrently\b|\btoday\b|\bnext (match|game)\b|\blast (match|game)\b",
    re.IGNORECASE,
)


class QuestionFileError(Exception):
    pass


def load_questions(path: Path = QUESTIONS_PATH) -> list[dict]:
    return yaml.safe_load(path.read_text(encoding="utf-8"))["questions"]


def validate_questions(questions: list[dict], require_unaccented: bool = False) -> None:
    """Raises QuestionFileError naming the first broken rule. The unaccented rule waits for the full set."""
    for entry in questions:
        _check_entry(entry)
    ids = [entry["id"] for entry in questions]
    if len(set(ids)) != len(ids):
        raise QuestionFileError(f"duplicate ids: {sorted({i for i in ids if ids.count(i) > 1})}")
    low, high = COUNT_RANGE
    if not low <= len(questions) <= high:
        raise QuestionFileError(f"the set needs between {low} and {high} questions, found {len(questions)}")
    for type_, minimum in MIN_PER_TYPE.items():
        found = sum(entry["type"] == type_ for entry in questions)
        if found < minimum:
            raise QuestionFileError(f"type {type_}: need at least {minimum}, found {found}")
    holdout = [entry for entry in questions if entry["split"] == "holdout"]
    low, high = HOLDOUT_RANGE
    if not low <= len(holdout) <= high:
        raise QuestionFileError(f"the holdout split needs {low} to {high} questions, found {len(holdout)}")
    for type_ in TYPES:
        if not any(entry["type"] == type_ for entry in holdout):
            raise QuestionFileError(f"the holdout split has no {type_} question")
    if require_unaccented and sum(bool(entry.get("unaccented_name")) for entry in questions) < 2:
        raise QuestionFileError("at least two questions need unaccented_name (FR-BE-23)")


def _check_entry(entry: dict) -> None:
    for field in REQUIRED:
        if field not in entry:
            raise QuestionFileError(f"{entry.get('id', '?')}: missing field {field}")
    name, type_ = entry["id"], entry["type"]
    if type_ not in TYPES:
        raise QuestionFileError(f"{name}: unknown type {type_}")
    if entry["split"] not in SPLITS:
        raise QuestionFileError(f"{name}: unknown split {entry['split']}")
    if entry["expected_status"] != EXPECTED_STATUS.get(type_, "answered"):
        raise QuestionFileError(f"{name}: expected_status {entry['expected_status']} does not fit type {type_}")
    if CURRENT_SEASON.search(entry["question"]):
        raise QuestionFileError(f"{name}: assumes a current season or date (FR-BE-45)")
    readings = entry.get("readings", [])
    if type_ in EXPECTED_STATUS:
        if readings:
            raise QuestionFileError(f"{name}: {type_} questions have no readings")
        return
    if "order_matters" not in entry:
        raise QuestionFileError(f"{name}: an answered question needs order_matters")
    wanted = (2, 3) if type_ == "ambiguous" else (1, 1)
    if not wanted[0] <= len(readings) <= wanted[1]:
        raise QuestionFileError(f"{name}: {type_} needs {wanted[0]} to {wanted[1]} readings, found {len(readings)}")
    for reading in readings:
        if not reading.get("sql"):
            raise QuestionFileError(f"{name}: a reading has no sql")
        if type_ == "ambiguous" and not reading.get("keywords"):
            raise QuestionFileError(f"{name}: every reading of an ambiguous question needs keywords")
