"""POST /api/speak (FR-BE-3): stream the answer as MP3 audio."""

import time
from typing import Annotated

from fastapi import APIRouter, Depends, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel

from app.deps import get_limiter, get_speaker
from app.errors import ApiError
from app.limits import Limiter, client_ip
from app.speaker import Speaker

MAX_TEXT_CHARS = 400  # FR-ST-12

router = APIRouter(prefix="/api")


class SpeakRequest(BaseModel):
    text: str


@router.post("/speak")
def speak(
    body: SpeakRequest,
    request: Request,
    speaker: Annotated[Speaker, Depends(get_speaker)],
    limiter: Annotated[Limiter, Depends(get_limiter)],
) -> StreamingResponse:
    text = body.text.strip()
    if not 1 <= len(text) <= MAX_TEXT_CHARS:  # before any upstream call, and before it uses quota
        raise ApiError("invalid_input", f"The text must be 1 to {MAX_TEXT_CHARS} characters.")
    limiter.hit("speak", client_ip(request))

    started = time.monotonic()
    # open() returns after the first audio chunk has arrived, so a failure up to then is still a normal JSON error
    # (the response has not started), and the time it took is the time to first byte.
    chunks = speaker.open(text)
    ttfb_ms = (time.monotonic() - started) * 1000
    return StreamingResponse(chunks, media_type="audio/mpeg", headers={"Server-Timing": f"ttfb;dur={ttfb_ms:.0f}"})
