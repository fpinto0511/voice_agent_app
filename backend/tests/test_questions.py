import pytest

from app.db import new_cursor, open_database
from app.sandbox import SandboxError, run_query
from evals.questions import (
    QuestionFileError,
    load_questions,
    validate_questions,
)

TYPES = ("simple", "join", "aggregate", "ambiguous", "off_topic", "unanswerable")
MINIMUMS = {"simple": 8, "join": 8, "aggregate": 8, "ambiguous": 6, "off_topic": 4, "unanswerable": 4}


def make(number: int, type_: str, split: str = "tuning") -> dict:
    """One valid entry of the given type, for testing the file rules without the real file."""
    entry = {"id": f"q{number:03d}", "question": f"Question {number}?", "type": type_, "split": split}
    if type_ in ("off_topic", "unanswerable"):
        entry["expected_status"] = "off_topic" if type_ == "off_topic" else "no_answer"
        return entry
    entry["expected_status"] = "answered"
    entry["order_matters"] = False
    count = 2 if type_ == "ambiguous" else 1
    entry["readings"] = [{"sql": "SELECT 1", "keywords": [f"word{n}"]} for n in range(count)]
    return entry


def valid_set(total: int = 50) -> list[dict]:
    """`total` valid entries: the per-type minimums first, then simple ones; 14 of them holdout, one per type plus extras."""
    types = [t for t, n in MINIMUMS.items() for _ in range(n)]
    types += ["simple"] * (total - len(types))
    entries = [make(number, type_) for number, type_ in enumerate(types[:total])]
    seen = set()
    holdout = 0
    for entry in entries:  # first one of each type, then more simple ones, up to 14
        if entry["type"] not in seen:
            seen.add(entry["type"])
            entry["split"] = "holdout"
            holdout += 1
    for entry in entries:
        if holdout < 14 and entry["split"] == "tuning" and entry["type"] == "simple":
            entry["split"] = "holdout"
            holdout += 1
    return entries


def rejects(entries: list[dict], message: str) -> None:
    with pytest.raises(QuestionFileError, match=message):
        validate_questions(entries)


def test_a_valid_set_passes():
    validate_questions(valid_set())


@pytest.mark.parametrize("field", ["id", "question", "type", "split", "expected_status"])
def test_a_missing_field_fails(field):
    entries = valid_set()
    del entries[3][field]
    rejects(entries, field)


def test_duplicate_ids_fail():
    entries = valid_set()
    entries[1]["id"] = entries[0]["id"]
    rejects(entries, "duplicate")


def test_unknown_type_or_split_fails():
    entries = valid_set()
    entries[0]["type"] = "hard"
    rejects(entries, "type")
    entries = valid_set()
    entries[0]["split"] = "dev"
    rejects(entries, "split")


@pytest.mark.parametrize("total,ok", [(50, True), (49, False), (60, True), (61, False)])
def test_count_boundaries(total, ok):
    entries = valid_set(total)
    if ok:
        validate_questions(entries)
    else:
        rejects(entries, "between 50 and 60")


def test_per_type_minimum_fails():
    entries = valid_set()
    first_ambiguous = next(e for e in entries if e["type"] == "ambiguous" and e["split"] == "tuning")
    first_ambiguous.clear()
    first_ambiguous.update(make(900, "simple"))
    rejects(entries, "ambiguous")


@pytest.mark.parametrize("holdout,ok", [(13, True), (17, True), (12, False), (18, False)])
def test_holdout_size(holdout, ok):
    entries = valid_set()
    for entry in entries:
        entry["split"] = "tuning"
    chosen = [next(e for e in entries if e["type"] == t) for t in TYPES]
    chosen += [e for e in entries if e["type"] == "simple" and e not in chosen][: holdout - len(TYPES)]
    for entry in chosen:
        entry["split"] = "holdout"
    if ok:
        validate_questions(entries)
    else:
        rejects(entries, "holdout")


def test_every_type_must_be_in_the_holdout():
    entries = valid_set()
    for entry in entries:
        if entry["type"] == "join":
            entry["split"] = "tuning"
    for entry in [e for e in entries if e["type"] == "simple"][: 3]:
        entry["split"] = "holdout"
    rejects(entries, "join")


def test_ambiguous_needs_two_or_three_readings_with_keywords():
    for readings in ([make(0, "simple")["readings"][0]], [{"sql": "SELECT 1", "keywords": ["a"]}] * 4):
        entries = valid_set()
        next(e for e in entries if e["type"] == "ambiguous")["readings"] = readings
        rejects(entries, "readings")
    entries = valid_set()
    next(e for e in entries if e["type"] == "ambiguous")["readings"][0]["keywords"] = []
    rejects(entries, "keywords")


def test_an_answered_question_has_exactly_one_reading():
    entries = valid_set()
    next(e for e in entries if e["type"] == "join")["readings"] = [{"sql": "SELECT 1"}, {"sql": "SELECT 2"}]
    rejects(entries, "readings")


@pytest.mark.parametrize("type_", ["off_topic", "unanswerable"])
def test_refusal_questions_have_no_readings(type_):
    entries = valid_set()
    next(e for e in entries if e["type"] == type_)["readings"] = [{"sql": "SELECT 1"}]
    rejects(entries, "readings")


def test_status_must_match_the_type():
    entries = valid_set()
    next(e for e in entries if e["type"] == "off_topic")["expected_status"] = "no_answer"
    rejects(entries, "expected_status")


@pytest.mark.parametrize(
    "text",
    ["Who won the league this season?", "Top scorer of the current season?", "Last season's champions?",
     "Who is currently top?", "Who scored today?", "The latest season winner?"],
)
def test_current_season_wording_fails(text):
    entries = valid_set()
    entries[0]["question"] = text
    rejects(entries, "FR-BE-45")


def test_two_unaccented_questions_are_required():
    entries = valid_set()
    for entry in [e for e in entries if e["type"] == "simple"][:2]:
        entry["unaccented_name"] = "Mbappe"
    validate_questions(entries, require_unaccented=True)
    entries[0].pop("unaccented_name", None)
    entries[1].pop("unaccented_name", None)
    with pytest.raises(QuestionFileError, match="unaccented_name"):
        validate_questions(entries, require_unaccented=True)


@pytest.mark.parametrize("type_", TYPES)
def test_each_type_minimum_is_enforced(type_):
    """Turn entries of `type_` into another type until one short of its minimum, keeping one holdout entry."""
    entries = valid_set()
    other = "unanswerable" if type_ == "off_topic" else "off_topic"
    keep_holdout = next(e for e in entries if e["type"] == type_ and e["split"] == "holdout")
    kept = 0
    for number, entry in enumerate(entries):
        if entry["type"] != type_:
            continue
        if entry is keep_holdout or kept < MINIMUMS[type_] - 2:
            kept += entry is not keep_holdout
            continue
        entries[number] = make(500 + number, other, entry["split"])
    rejects(entries, f"type {type_}")


def test_exactly_one_unaccented_question_fails():
    entries = valid_set()
    [entry] = [e for e in entries if e["type"] == "simple"][:1]
    entry["unaccented_name"] = "Mbappe"
    with pytest.raises(QuestionFileError, match="unaccented_name"):
        validate_questions(entries, require_unaccented=True)


def test_a_reading_without_sql_fails():
    entries = valid_set()
    next(e for e in entries if e["type"] == "join")["readings"] = [{"keywords": ["a"]}]
    rejects(entries, "no sql")


def test_an_answered_question_needs_order_matters():
    entries = valid_set()
    del next(e for e in entries if e["type"] == "aggregate")["order_matters"]
    rejects(entries, "order_matters")


@pytest.mark.parametrize("text", ["What are the odds for Celtic's next match?", "How far did he run in his last game?"])
def test_snapshot_relative_wording_fails(text):
    entries = valid_set()
    entries[0]["question"] = text
    rejects(entries, "FR-BE-45")


# --- the real file (needs the DuckDB file) ---------------------------------------------------------


@pytest.fixture(scope="module")
def questions():
    return load_questions()


@pytest.fixture(scope="module")
def cursor(db_path):
    db = open_database(db_path)
    yield new_cursor(db)
    db.close()


@pytest.mark.data
def test_the_real_file_is_valid(questions):
    validate_questions(questions, require_unaccented=True)


@pytest.mark.data
def test_every_reference_sql_runs_on_the_real_file(questions, cursor):
    problems = []
    for entry in questions:
        for reading in entry.get("readings", []):
            try:
                result = run_query(cursor, reading["sql"])
            except SandboxError as error:
                problems.append(f"{entry['id']}: {error}")
                continue
            if not result.rows and not entry.get("expected_empty"):
                problems.append(f"{entry['id']}: no rows (set expected_empty if that is the answer)")
            if result.truncated:
                problems.append(f"{entry['id']}: result is truncated")
    assert not problems, "\n".join(problems)


@pytest.mark.data
def test_unaccented_names_match_an_accented_row(questions, cursor):
    flagged = [q for q in questions if q.get("unaccented_name")]
    assert len(flagged) >= 2
    for entry in flagged:
        name = entry["unaccented_name"]
        assert name.isascii() and name.lower() in entry["question"].lower(), entry["id"]
        rows = cursor.execute(
            "SELECT count(*) FROM players WHERE strip_accents(lower(name)) LIKE '%' || ? || '%' AND name <> strip_accents(name)",
            [name.lower()],
        ).fetchone()
        assert rows[0] > 0, f"{entry['id']}: no accented player matches {name}"
