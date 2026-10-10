from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.errors import add_error_handlers
from app.settings import get_settings


def create_app() -> FastAPI:
    app = FastAPI()
    add_error_handlers(app)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=get_settings().ALLOWED_ORIGINS,
        allow_methods=["GET", "POST"],
        allow_headers=["*"],
        expose_headers=["Server-Timing"],
    )

    @app.get("/health")
    def health() -> dict[str, str]:
        # No external calls and no rate limit (FR-BE-4): the frontend calls this on page load to wake the backend.
        return {"status": "ok"}

    return app


app = create_app()
