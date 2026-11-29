# Runs one chat turn as a sequence of pipeline steps and yields SSE event
# strings as they're ready. Only calls steps in order; no business logic.
from collections.abc import AsyncIterator

from app import config
from app.core.errors import AppError
from app.core.messages import t
from app.core.sse import format_event
from app.pipeline import stt
from app.schemas import ChatRequest, DoneEvent, ErrorEvent, MetaEvent


async def run_chat_turn(
    request: ChatRequest, audio_bytes: bytes | None, audio_mime: str | None
) -> AsyncIterator[str]:
    """Yield SSE chunks for one turn: a `meta` event with the transcript,
    then (not yet implemented) the retrieval/draft/verify pipeline from
    UC-03 onward, then `done`."""
    try:
        transcript, language = _resolve_transcript(request, audio_bytes, audio_mime)
    except AppError as error:
        yield format_event(_error_event(error))
        return

    input_mode = "voice" if audio_bytes is not None else "text"
    yield format_event(MetaEvent(transcript=transcript, stt_language=language, input_mode=input_mode))
    # UC-03 onward (extract/retrieve/draft/verify/safety) is out of scope here.
    yield format_event(DoneEvent())


def _resolve_transcript(
    request: ChatRequest, audio_bytes: bytes | None, audio_mime: str | None
) -> tuple[str, str | None]:
    if audio_bytes is None:
        return request.text or "", None
    if config.DEMO_MODE:
        raise AppError("STT_UNAVAILABLE", 200, "error.STT_UNAVAILABLE")

    result = stt.transcribe(audio_bytes, audio_mime or "")
    if result.is_empty:
        raise AppError("EMPTY_TRANSCRIPT", 200, "error.EMPTY_TRANSCRIPT")
    return result.transcript, result.language


def _error_event(error: AppError) -> ErrorEvent:
    retryable = error.code in {"STT_FAILED", "RATE_LIMITED"}
    message = t(error.message_key, **error.vars)
    return ErrorEvent(code=error.code, message=message, retryable=retryable)
