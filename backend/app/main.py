from contextlib import asynccontextmanager, closing

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.agent.providers.factory import get_provider
from app.db import open_database
from app.deps import get_system_prompt
from app.elevenlabs import ElevenLabsClient
from app.errors import add_error_handlers
from app.limits import build_limiter
from app.logs import stdout_logging
from app.routes.ask import router as ask_router
from app.routes.speak import router as speak_router
from app.routes.transcribe import router as transcribe_router
from app.settings import get_settings
from app.speaker import build_speaker


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings = get_settings()
    # Everything routes share is created once here; a bad config stops the service before it takes traffic.
    with closing(open_database(settings.DATA_PATH)) as db, stdout_logging():
        app.state.db = db
        app.state.llm = get_provider(settings)
        get_system_prompt()
        yield


def create_app() -> FastAPI:
    app = FastAPI(lifespan=lifespan)
    app.state.limiter = build_limiter(get_settings())  # just counters in memory, so no startup hook is needed
    app.state.elevenlabs = ElevenLabsClient(get_settings().ELEVENLABS_API_KEY, get_settings().ELEVENLABS_TIMEOUT_SECONDS)
    app.state.speaker = build_speaker(get_settings(), app.state.elevenlabs)  # cache and budget in memory
    add_error_handlers(app)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=get_settings().ALLOWED_ORIGINS,
        allow_methods=["GET", "POST"],
        allow_headers=["*"],
        expose_headers=["Server-Timing"],
    )
    app.include_router(ask_router)
    app.include_router(speak_router)
    app.include_router(transcribe_router)

    @app.get("/health")
    def health() -> dict[str, str]:
        # No external calls and no rate limit (FR-BE-4): the frontend calls this on page load to wake the backend.
        return {"status": "ok"}

    return app


app = create_app()
