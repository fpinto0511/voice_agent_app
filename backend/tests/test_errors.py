import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from pydantic import BaseModel

from app.errors import STATUS, ApiError, add_error_handlers

app = FastAPI()
add_error_handlers(app)


class Body(BaseModel):
    question: str


@app.get("/raise/{code}")
def raise_error(code: str):
    raise ApiError(code, "boom")


@app.get("/too-big")
def too_big():
    raise ApiError("invalid_input", "Audio too long.", status=413)


@app.post("/validate")
def validate(body: Body):
    return {}


client = TestClient(app)


@pytest.mark.parametrize("code,status", STATUS.items())
def test_each_code_returns_contract_shape_and_status(code, status):
    r = client.get(f"/raise/{code}")
    assert r.status_code == status
    assert r.json() == {"error": {"code": code, "message": "boom"}}


def test_all_contract_codes_are_covered():
    assert STATUS == {
        "invalid_input": 422,
        "rate_limited": 429,
        "daily_cap_reached": 503,
        "llm_unavailable": 502,
        "no_speech": 422,
        "stt_unavailable": 502,
        "tts_unavailable": 502,
        "invalid_signature": 403,
    }


def test_oversize_audio_is_invalid_input_413():
    r = client.get("/too-big")
    assert r.status_code == 413
    assert r.json()["error"]["code"] == "invalid_input"


def test_validation_failure_uses_contract_shape():
    r = client.post("/validate", json={})
    assert r.status_code == 422
    body = r.json()
    assert body["error"]["code"] == "invalid_input"
    assert "detail" not in body
