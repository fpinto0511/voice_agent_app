import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from pydantic import BaseModel

from app.errors import STATUS, ApiError, add_error_handlers
from app.main import create_app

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


@app.get("/slow-down")
def slow_down():
    raise ApiError("rate_limited", "Wait.", headers={"Retry-After": "30"})


def test_an_error_can_carry_response_headers():
    r = client.get("/slow-down")
    assert r.status_code == 429
    assert r.headers["retry-after"] == "30"
    assert r.json() == {"error": {"code": "rate_limited", "message": "Wait."}}


def test_validation_failure_uses_contract_shape():
    r = client.post("/validate", json={})
    assert r.status_code == 422
    body = r.json()
    assert body["error"]["code"] == "invalid_input"
    assert "detail" not in body


def test_real_app_has_the_error_handlers_installed():
    real_app = create_app()

    @real_app.get("/raise")
    def raise_error():
        raise ApiError("rate_limited", "Slow down.")

    @real_app.post("/validate")
    def validate(body: Body):
        return {}

    real = TestClient(real_app)
    limited = real.get("/raise")
    assert limited.status_code == 429
    assert limited.json() == {"error": {"code": "rate_limited", "message": "Slow down."}}
    invalid = real.post("/validate", json={})
    assert invalid.status_code == 422
    assert invalid.json()["error"]["code"] == "invalid_input"
