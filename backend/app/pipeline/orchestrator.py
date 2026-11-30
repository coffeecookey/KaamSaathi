# Runs one chat turn as a sequence of pipeline steps and yields SSE event
# strings as they're ready. Only calls steps in order; no business logic.
from collections.abc import AsyncIterator

from app import config
from app.core.errors import AppError
from app.core.messages import t
from app.core.sse import format_event
from app.pipeline import stt
from app.pipeline.extract import extract_entities
from app.pipeline.retrieve import retrieve_chunks
from app.pipeline.web import web_search
from app.schemas import (
    ChatRequest,
    DoneEvent,
    ErrorEvent,
    MetaEvent,
    MetaUpdateEvent,
    RetrievalResult,
    RetrieveMeta,
    StepEvent,
)


async def run_chat_turn(
    request: ChatRequest, audio_bytes: bytes | None, audio_mime: str | None
) -> AsyncIterator[str]:
    """Yield SSE chunks for one turn: a `meta` event with the transcript and
    its extracted entities (UC-03), a `step` event with the UC-04 retrieval
    debug meta, a `meta_update` event if UC-05's web fallback ran, then (not
    yet implemented) draft/verify/safety, then `done`."""
    try:
        transcript, language = _resolve_transcript(request, audio_bytes, audio_mime)
    except AppError as error:
        yield format_event(_error_event(error))
        return

    input_mode = "voice" if audio_bytes is not None else "text"
    # known_models should come from the company's Chroma collection metadata
    # (UC-14), which isn't implemented yet; an empty list just means every
    # model candidate comes back model_known=False until ingest exists.
    entities = extract_entities(transcript, request.history, known_models=[])
    yield format_event(
        MetaEvent(transcript=transcript, stt_language=language, input_mode=input_mode, entities=entities)
    )

    try:
        retrieval = retrieve_chunks(transcript, request.history, entities, request.company)
    except AppError as error:
        yield format_event(_error_event(error))
        return
    yield format_event(StepEvent(step="retrieve", meta=_retrieve_meta(retrieval)))

    if _should_search_web(retrieval):
        web_result = web_search(retrieval.keywords, entities.error_code, entities.model)
        yield format_event(MetaUpdateEvent(web_used=web_result.used, web_error=web_result.error))
    # UC-06 onward (draft/verify/safety) is out of scope here.
    yield format_event(DoneEvent())


def _should_search_web(retrieval: RetrievalResult) -> bool:
    return retrieval.weak and config.WEB_ENABLED and not config.DEMO_MODE


def _retrieve_meta(retrieval: RetrievalResult) -> RetrieveMeta:
    return RetrieveMeta(
        keywords=retrieval.keywords,
        filter_used=retrieval.filter_used,
        best_sim=retrieval.best_sim,
        rewrite_fallback=retrieval.rewrite_fallback,
    )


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
