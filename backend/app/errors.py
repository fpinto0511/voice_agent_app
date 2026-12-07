from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

# Codes and statuses from docs/api-contract.md.
STATUS = {
    "invalid_input": 422,
    "rate_limited": 429,
    "daily_cap_reached": 503,
    "llm_unavailable": 502,
    "no_speech": 422,
    "stt_unavailable": 502,
    "tts_unavailable": 502,
    "invalid_signature": 403,
}


class ApiError(Exception):
    def __init__(self, code: str, message: str, status: int | None = None, headers: dict[str, str] | None = None):
        self.code = code
        self.message = message
        # Oversize audio is invalid_input with 413, so a caller may override the default.
        self.status = status or STATUS[code]
        self.headers = headers  # e.g. Retry-After on a rate limit


def error_response(code: str, message: str, status: int, headers: dict[str, str] | None = None) -> JSONResponse:
    return JSONResponse({"error": {"code": code, "message": message}}, status_code=status, headers=headers)


def add_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(ApiError)
    async def handle_api_error(request: Request, exc: ApiError):
        return error_response(exc.code, exc.message, exc.status, exc.headers)

    @app.exception_handler(RequestValidationError)
    async def handle_validation_error(request: Request, exc: RequestValidationError):
        return error_response("invalid_input", "The request is not valid.", 422)
