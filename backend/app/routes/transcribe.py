"""POST /api/transcribe (FR-BE-1): the raw recorded audio in, `{text}` out."""

import json
import logging
import time
from typing import Annotated

from fastapi import APIRouter, Depends, Request, Response
from fastapi.concurrency import run_in_threadpool

from app.deps import get_elevenlabs, get_limiter
from app.elevenlabs import ElevenLabsClient, ElevenLabsUnavailable
from app.errors import ApiError
from app.limits import Limiter, client_ip
from app.settings import get_settings

# About 100 ms of the recorder's audio plus its container header. Below this there is nothing to hear (FR-ST-3).
MIN_AUDIO_BYTES = 800

router = APIRouter(prefix="/api")
logger = logging.getLogger(__name__)


async def read_audio(request: Request, max_bytes: int) -> bytes:
    """The body, refused as soon as it passes the cap: the browser's recorder gives no duration, so size stands in for 15 s."""
    too_big = ApiError("invalid_input", "The recording is too long.", status=413)
    if int(request.headers.get("content-length") or 0) > max_bytes:
        raise too_big
    audio = b""
    async for chunk in request.stream():  # a chunked upload has no Content-Length, so count as it arrives
        audio += chunk
        if len(audio) > max_bytes:
            raise too_big
    return audio


@router.post("/transcribe")
async def transcribe(
    request: Request,
    response: Response,
    eleven: Annotated[ElevenLabsClient, Depends(get_elevenlabs)],
    limiter: Annotated[Limiter, Depends(get_limiter)],
) -> dict:
    content_type = request.headers.get("content-type", "")
    if not content_type.lower().startswith("audio/"):
        raise ApiError("invalid_input", "Send the recording as audio.")
    audio = await read_audio(request, get_settings().TRANSCRIBE_MAX_BYTES)
    if len(audio) < MIN_AUDIO_BYTES:
        raise ApiError("no_speech", "I didn't hear anything. Try again.")
    # The limiter runs after validation on purpose: a rejected clip never reaches ElevenLabs, so it costs
    # no quota there, only bandwidth (FR-ST-21).
    limiter.hit("transcribe", client_ip(request))

    started = time.monotonic()
    try:
        text = await run_in_threadpool(eleven.transcribe, audio, content_type)  # a blocking call, kept off the event loop
    except ElevenLabsUnavailable as error:
        # The reason is the upstream status or exception type, never the body: it shows from the logs whether
        # ElevenLabs blocks Cloud Run's IPs.
        log_transcribe(status="stt_unavailable", reason=str(error), ms=ms_since(started))
        raise ApiError("stt_unavailable", "Speech recognition is unavailable right now. Please try again.") from None
    ms = ms_since(started)
    log_transcribe(status="no_speech" if not text else "ok", ms=ms)
    if not text:
        raise ApiError("no_speech", "I didn't hear anything. Try again.")
    response.headers["Server-Timing"] = f"stt;dur={ms}"
    return {"text": text}


def ms_since(started: float) -> int:
    return round((time.monotonic() - started) * 1000)


def log_transcribe(**fields) -> None:
    """One JSON line per call (NFR-BE-11). The audio and the text are not logged."""
    logger.info(json.dumps({"event": "transcribe", **fields}))
