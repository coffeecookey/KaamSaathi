# POST /chat: validates the multipart request, then hands off to the
# orchestrator and streams its SSE events back. No business logic here.
import json
import logging
import re

from fastapi import APIRouter, Depends, Form, UploadFile
from fastapi.responses import StreamingResponse

from app import config
from app.core import chroma_store, demo_mode
from app.core.auth import require_technician
from app.core.errors import AppError
from app.core.sse import stream_with_heartbeat
from app.core.text_norm import normalise
from app.pipeline.orchestrator import run_chat_turn
from app.schemas import ChatRequest, HistoryTurn, Technician

logger = logging.getLogger(__name__)

router = APIRouter()


@router.post("/chat")
async def chat(
    session_id: str = Form(...),
    company: str = Form(config.COMPANY_DEFAULT),
    text: str | None = Form(None),
    history: str = Form("[]"),
    audio: UploadFile | None = None,
    technician: Technician = Depends(require_technician),
):
    """Validate one turn's inputs and stream the orchestrator's SSE events.
    Requires a signed-in technician; their profile supplies the language hint."""
    audio_bytes, audio_mime = await _read_audio(audio)
    stripped_text = text.strip() if text else None
    if audio_bytes and stripped_text:
        raise AppError("AMBIGUOUS_INPUT", 400, "error.AMBIGUOUS_INPUT")
    if not audio_bytes:
        stripped_text = _validate_text(stripped_text)

    request = ChatRequest(
        session_id=session_id,
        company=_validate_company(company),
        text=stripped_text,
        history=_parse_history(history),
        preferred_language=technician.preferred_language,
    )
    pipeline = (
        demo_mode.run_demo_turn(request.session_id, request.text, request.history, audio_bytes is not None)
        if config.DEMO_MODE
        else run_chat_turn(request, audio_bytes, audio_mime)
    )
    stream = stream_with_heartbeat(pipeline, config.SSE_HEARTBEAT_S)
    return StreamingResponse(
        stream,
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no", "Connection": "keep-alive"},
    )


async def _read_audio(audio: UploadFile | None) -> tuple[bytes | None, str | None]:
    if audio is None:
        return None, None
    if audio.content_type not in config.AUDIO_MIME_ALLOWED:
        raise AppError("UNSUPPORTED_AUDIO", 415, "error.UNSUPPORTED_AUDIO")
    body = await audio.read()
    if len(body) > config.AUDIO_MAX_BYTES:
        raise AppError("AUDIO_TOO_LARGE", 413, "error.AUDIO_TOO_LARGE")
    return body, audio.content_type


def _validate_text(stripped_text: str | None) -> str:
    if not stripped_text or not normalise(stripped_text):
        raise AppError("EMPTY_INPUT", 400, "error.EMPTY_INPUT")
    if len(stripped_text) > config.TEXT_MAX_CHARS:
        raise AppError("TEXT_TOO_LONG", 400, "error.TEXT_TOO_LONG")
    return stripped_text


def _validate_company(company: str) -> str:
    if not re.match(config.COMPANY_SLUG_REGEX, company):
        raise AppError("INVALID_COMPANY", 400, "error.INVALID_COMPANY")
    chroma_store.get_collection(company)  # raises UNKNOWN_COMPANY before streaming starts
    return company


def _parse_history(history_json: str) -> list[HistoryTurn]:
    """Parse and validate the client's history field (UC-10). Any problem --
    bad JSON, a turn that doesn't match HistoryTurn, too many turns or chars
    -- is logged and treated as `[]`; it never fails the turn."""
    try:
        turns = [HistoryTurn.model_validate(turn) for turn in json.loads(history_json)]
    except (json.JSONDecodeError, ValueError, TypeError):
        logger.warning("invalid history JSON, treating as empty: %r", history_json[:200])
        return []
    total_chars = sum(len(turn.text) for turn in turns)
    if len(turns) > config.HISTORY_MAX_TURNS or total_chars > config.HISTORY_MAX_CHARS:
        logger.warning("history over limits (%d turns, %d chars), treating as empty", len(turns), total_chars)
        return []
    return turns
