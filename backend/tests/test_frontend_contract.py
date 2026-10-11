"""The frontend's JSON fixtures must still be answers the backend could produce (#67).

The frontend is built and tested against these files, so a drift here means the UI
passes its own tests but breaks against the real server.
"""

import json
import re
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.charts import CHART_TYPES, validate_chart_spec
from app.errors import STATUS
from tests.fakes import FakeLLM
from tests.test_ask import CONTRACT_KEYS
from tests.test_ask_stream import answered, db, make_app, parse_sse, stream  # noqa: F401  (db is a fixture)

FRONTEND = Path(__file__).resolve().parents[2] / "frontend" / "src"
FIXTURES = FRONTEND / "fixtures"
ASK_FIXTURES = sorted(
    p for p in FIXTURES.glob("*.json") if not p.name.startswith("error-")
)
ERROR_FIXTURES = sorted(FIXTURES.glob("error-*.json"))


def load(path):
    return json.loads(path.read_text(encoding="utf-8"))


def duckdb_type(value):
    return "DOUBLE" if isinstance(value, (int, float)) else "VARCHAR"


def test_fixtures_are_found():
    assert {"bar", "value", "table", "no-answer", "off-topic"} <= {
        p.stem for p in ASK_FIXTURES
    }
    assert len(ERROR_FIXTURES) == len(STATUS)


@pytest.mark.parametrize("path", ASK_FIXTURES, ids=lambda p: p.stem)
def test_ask_fixture_has_the_backend_response_keys(path):
    assert set(load(path)) == CONTRACT_KEYS


@pytest.mark.parametrize("path", ASK_FIXTURES, ids=lambda p: p.stem)
def test_ask_fixture_chart_spec_passes_the_backend_validator(path):
    fixture = load(path)
    spec = fixture["chart_spec"]
    assert spec["type"] in CHART_TYPES
    if not fixture["rows"]:
        # the validator turns any chart over an empty result into a table
        assert spec == {"type": "table"}
        return
    columns = list(fixture["rows"][0])
    types = [duckdb_type(fixture["rows"][0][c]) for c in columns]
    rows = [tuple(r[c] for c in columns) for r in fixture["rows"]]
    kept, _, reason = validate_chart_spec(spec, columns, types, rows)
    assert (kept, reason) == (spec, None)


@pytest.mark.parametrize("path", ERROR_FIXTURES, ids=lambda p: p.stem)
def test_error_fixture_code_is_a_backend_error_code(path):
    body = load(path)
    assert list(body) == ["error"]
    assert set(body["error"]) == {"code", "message"}
    assert body["error"]["code"] == path.stem.removeprefix("error-")
    assert body["error"]["code"] in STATUS


def test_every_backend_error_code_is_in_the_frontend_type():
    types_ts = (FRONTEND / "api" / "types.ts").read_text(encoding="utf-8")
    union = types_ts.split("export type ErrorCode =")[1].split("export interface")[0]
    assert set(re.findall(r"'(\w+)'", union)) == set(STATUS)


def ts_union(name):
    types_ts = (FRONTEND / "api" / "types.ts").read_text(encoding="utf-8")
    union = types_ts.split(f"export type {name} =")[1].split("export ")[0]
    return set(re.findall(r"'(\w+)'", union))


def test_the_real_stream_is_what_the_frontend_reads(db):  # noqa: F811
    app = make_app(db, FakeLLM(answered()))
    events = parse_sse(stream(TestClient(app)).text)
    handled = set(
        re.findall(
            r"event === '(\w+)'",
            (FRONTEND / "api" / "askStream.ts").read_text(encoding="utf-8"),
        )
    )

    assert {name for name, _ in events} <= handled
    progress = [data for name, data in events if name == "progress"]
    assert progress
    assert all(set(data) == {"stage", "step"} for data in progress)
    assert {data["stage"] for data in progress} <= ts_union("ProgressStage")
    name, result = events[-1]
    assert name == "result"
    assert set(result) == CONTRACT_KEYS | {"timings"}
    assert set(result["timings"]) == {"llm_ms", "sql_ms", "total_ms"}
