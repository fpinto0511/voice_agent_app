"""The frontend's JSON fixtures must still be answers the backend could produce (#67).

The frontend is built and tested against these files, so a drift here means the UI
passes its own tests but breaks against the real server.
"""

import json
import re
from pathlib import Path

import pytest

from app.charts import CHART_TYPES, validate_chart_spec
from app.errors import STATUS
from tests.test_ask import CONTRACT_KEYS

FRONTEND = Path(__file__).resolve().parents[2] / "frontend" / "src"
FIXTURES = FRONTEND / "fixtures"
ASK_FIXTURES = sorted(p for p in FIXTURES.glob("*.json") if not p.name.startswith("error-"))
ERROR_FIXTURES = sorted(FIXTURES.glob("error-*.json"))


def load(path):
    return json.loads(path.read_text(encoding="utf-8"))


def duckdb_type(value):
    return "DOUBLE" if isinstance(value, (int, float)) else "VARCHAR"


def test_fixtures_are_found():
    assert len(ASK_FIXTURES) == 10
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
