# POST /chat: validates the multipart request, then hands off to the
# orchestrator and streams its SSE events back. No business logic here.
import json
import re

from fastapi import APIRouter, Form, UploadFile
from fastapi.responses import StreamingResponse

from app import config
from app.core import chroma_store
from app.core.errors import AppError
from app.core.text_norm import normalise
from app.pipeline.orchestrator import run_chat_turn
from app.schemas import ChatRequest, HistoryTurn

router = APIRouter()


@router.post("/chat")
async def chat(
    session_id: str = Form(...),
    company: str = Form(config.COMPANY_DEFAULT),
    text: str | None = Form(None),
    history: str = Form("[]"),
    audio: UploadFile | None = None,
):
    """Validate one turn's inputs and stream the orchestrator's SSE events."""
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
    )
    return StreamingResponse(
        run_chat_turn(request, audio_bytes, audio_mime), media_type="text/event-stream"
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
    try:
        turns = [HistoryTurn.model_validate(turn) for turn in json.loads(history_json)]
    except (json.JSONDecodeError, ValueError) as exc:
        raise AppError("HISTORY_TOO_LONG", 400, "error.HISTORY_TOO_LONG") from exc
    total_chars = sum(len(turn.text) for turn in turns)
    if len(turns) > config.HISTORY_MAX_TURNS or total_chars > config.HISTORY_MAX_CHARS:
        raise AppError("HISTORY_TOO_LONG", 400, "error.HISTORY_TOO_LONG")
    return turns
