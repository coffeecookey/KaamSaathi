# Runs one chat turn as a sequence of pipeline steps and yields SSE event
# strings as they're ready. Only calls steps in order; no business logic.
import logging
import time
import uuid
from collections.abc import Generator, Iterator
from dataclasses import dataclass

from app import config
from app.core.errors import AppError
from app.core.messages import t
from app.core.sse import format_event
from app.pipeline import draft, safety, stt, verify
from app.pipeline.extract import extract_entities
from app.pipeline.retrieve import retrieve_chunks
from app.pipeline.verify import VerifyFailure
from app.pipeline.web import web_search
from app.schemas import (
    ChatRequest,
    DoneEvent,
    DraftCandidate,
    DraftResult,
    Entities,
    ErrorEvent,
    FollowupEvent,
    HistoryTurn,
    LabeledSource,
    MetaEvent,
    MetaUpdateEvent,
    RefusalEvent,
    ResolvedEvent,
    RetrievalResult,
    StepEvent,
    VerifiedStep,
    WarningEvent,
)

logger = logging.getLogger(__name__)


@dataclass
class TurnContext:
    """Per-turn invariants threaded through the pipeline so every SSE event
    carries the same turn_id and `done` can report latency_ms (UC-08).
    `best_sim` and `previous_was_followup` are filled in once retrieval and
    history are read, for the UC-11 follow-up rule."""

    turn_id: str
    started: float
    web_checked: bool = False
    best_sim: float = 0.0
    previous_was_followup: bool = False


def run_chat_turn(
    request: ChatRequest, audio_bytes: bytes | None, audio_mime: str | None
) -> Iterator[str]:
    """Yield SSE chunks for one turn: `meta` (UC-01..03), `meta_update`
    (UC-04/05), a `warning` banner if matched (UC-07), the UC-06
    draft/verify result (`step`, `followup`, `refusal` or `resolved`), then
    `done`. Every event carries this turn's turn_id (UC-08)."""
    ctx = TurnContext(turn_id=uuid.uuid4().hex, started=time.monotonic())

    try:
        transcript, language = _resolve_transcript(request, audio_bytes, audio_mime)
    except AppError as error:
        yield format_event("error", _error_event(ctx, error))
        return

    input_mode = "voice" if audio_bytes is not None else "text"
    entities = extract_entities(transcript, request.history, known_models=[])
    yield format_event("meta", MetaEvent(
        turn_id=ctx.turn_id, session_id=request.session_id, demo_mode=config.DEMO_MODE,
        input_mode=input_mode, transcript=transcript, stt_language=language,
        entities=entities, web_enabled=config.WEB_ENABLED,
    ))

    draft_result, sources = yield from _draft_turn(ctx, request, transcript, entities)
    if draft_result is not None:
        ctx.previous_was_followup = _previous_outcome_was_followup(request.history)
        yield from _draft_result_events(ctx, draft_result, sources, transcript, entities)


_DraftTurnResult = Generator[str, None, "tuple[DraftResult | None, list[LabeledSource]]"]


def _draft_turn(
    ctx: TurnContext, request: ChatRequest, transcript: str, entities: Entities
) -> _DraftTurnResult:
    """Run UC-04/05 retrieval and the UC-06 draft call, yielding their
    meta_update/error/refusal events along the way. Returns the parsed
    draft result and this turn's sources for the caller to continue with,
    or `(None, [])` once the turn has already ended (error/no_sources)."""
    try:
        meta_update_events, sources = _retrieve_and_build_sources(ctx, request, transcript, entities)
    except AppError as error:
        yield format_event("error", _error_event(ctx, error))
        return None, []
    yield from meta_update_events

    if not sources:
        yield from _no_sources_refusal(ctx, transcript)
        return None, []

    try:
        draft_result = draft.draft_steps(transcript, request.history, sources, request.preferred_language)
    except AppError as error:
        yield format_event("error", _error_event(ctx, error))
        return None, []
    # UC-09 needs the reply language before any step/followup/refusal/resolved
    # event, to pick a speechSynthesis voice for it.
    yield format_event("meta_update", MetaUpdateEvent(turn_id=ctx.turn_id, language=draft_result.language))
    return draft_result, sources


def _previous_outcome_was_followup(history: list[HistoryTurn]) -> bool:
    """UC-11: never ask two follow-up questions in a row."""
    return bool(history) and history[-1].outcome == "followup"


def _no_sources_refusal(ctx: TurnContext, transcript: str) -> Iterator[str]:
    yield from _warning_events(ctx, None, transcript)
    yield format_event("refusal", _refusal_event(ctx, "no_sources"))
    yield format_event("done", _done_event(ctx, steps_shown=0, dropped_steps=0))


def _should_search_web(retrieval: RetrievalResult) -> bool:
    return retrieval.weak and config.WEB_ENABLED and not config.DEMO_MODE


def _retrieve_and_build_sources(
    ctx: TurnContext, request: ChatRequest, transcript: str, entities: Entities
) -> tuple[list[str], list[LabeledSource]]:
    """Run UC-04 retrieval and the UC-05 web fallback, returning their
    `meta_update` SSE events plus this turn's M1../W1.. labelled sources for
    UC-06 drafting. Sets `ctx.web_checked` if the web fallback was
    attempted, and `ctx.best_sim` for the UC-11 follow-up rule."""
    retrieval = retrieve_chunks(transcript, request.history, entities, request.company)
    ctx.best_sim = retrieval.best_sim
    events = [format_event("meta_update", MetaUpdateEvent(
        turn_id=ctx.turn_id, keywords=retrieval.keywords, filter_used=retrieval.filter_used,
        best_sim=retrieval.best_sim, rewrite_fallback=retrieval.rewrite_fallback,
    ))]

    web_results = []
    if _should_search_web(retrieval):
        ctx.web_checked = True
        web_result = web_search(retrieval.keywords, entities.error_code, entities.model)
        web_results = web_result.results
        events.append(format_event("meta_update", MetaUpdateEvent(
            turn_id=ctx.turn_id, web_used=web_result.used, web_error=web_result.error,
        )))

    return events, draft.build_sources(retrieval.chunks, web_results)


def _draft_result_events(
    ctx: TurnContext, draft_result: DraftResult, sources: list[LabeledSource], question: str, entities: Entities,
) -> Iterator[str]:
    """Turn a parsed UC-06 draft result into this turn's remaining SSE
    events: `resolved` short-circuits first (after a UC-07 safety check on
    the question alone); otherwise verify candidates in order -- a step
    that passes wins over a follow-up (UC-11 edge case 3) -- and only then
    consider a follow-up question, or refuse if neither applies."""
    if draft_result.resolved:
        yield from _warning_events(ctx, None, question)
        yield format_event("resolved", ResolvedEvent(turn_id=ctx.turn_id, text=t("resolved.default")))
        yield format_event("done", _done_event(ctx, steps_shown=0, dropped_steps=0))
        return

    answer_step, dropped = _verify_candidates(draft_result, sources)
    if answer_step is not None:
        warning_event, answer_step = _apply_safety(ctx, answer_step, question)
        if warning_event:
            yield format_event("warning", warning_event)
        yield format_event("step", _step_event(ctx, answer_step))
        yield format_event("done", _done_event(ctx, steps_shown=1, dropped_steps=dropped))
        return

    followup_question = _effective_followup_question(ctx, draft_result, entities)
    yield from _warning_events(ctx, None, question)
    if followup_question:
        yield format_event("followup", FollowupEvent(turn_id=ctx.turn_id, question=followup_question))
    else:
        had_candidates = bool(draft_result.steps[: config.MAX_DRAFT_CANDIDATES])
        reason = "all_steps_unverified" if had_candidates else "no_grounded_answer"
        yield format_event("refusal", _refusal_event(ctx, reason))
    yield format_event("done", _done_event(ctx, steps_shown=0, dropped_steps=dropped))


def _effective_followup_question(ctx: TurnContext, draft_result: DraftResult, entities: Entities) -> str | None:
    """Decide this turn's UC-11 follow-up question, if any: never two in a
    row; otherwise the LLM's question if it asked and it is one short
    question, else the deterministic rule's fixed question when the model
    AND error code are both unknown and retrieval is weak, else none."""
    if ctx.previous_was_followup:
        return None
    wants_followup = draft_result.needs_followup or _rule_wants_followup(entities, ctx.best_sim)
    if not wants_followup:
        return None
    return _valid_followup_question(draft_result.followup_question) or t("followup.default")


def _rule_wants_followup(entities: Entities, best_sim: float) -> bool:
    """Deterministic override (UC-11 step 2): forces a follow-up even if the
    LLM didn't ask, so the technician is never left with a guess when
    neither entity is known and retrieval barely matched anything."""
    return entities.model is None and entities.error_code is None and best_sim < config.WEAK_SIM_THRESHOLD


def _valid_followup_question(question: str | None) -> str | None:
    """A usable LLM follow-up question: present, one question, and short
    enough (UC-11 edge case 4); otherwise the caller falls back to the
    fixed locale question."""
    if not question or len(question) > config.FOLLOWUP_QUESTION_MAX_CHARS or question.count("?") > 1:
        return None
    return question


def _verify_candidates(
    draft_result: DraftResult, sources: list[LabeledSource]
) -> tuple[VerifiedStep | None, int]:
    """Verify draft candidates in order, stopping at MAX_STEPS_PER_TURN
    passes (1). Returns that step (or None if every candidate failed) and
    how many candidates were dropped along the way (UC-06)."""
    streamed, dropped, answer_step = 0, 0, None
    for candidate in draft_result.steps[: config.MAX_DRAFT_CANDIDATES]:
        if streamed >= config.MAX_STEPS_PER_TURN:
            break
        step_or_failure = verify.verify_step(candidate, sources, draft_result.language)
        if isinstance(step_or_failure, VerifyFailure):
            dropped += 1
            _log_dropped_step(candidate, step_or_failure)
            continue
        answer_step, streamed = step_or_failure, streamed + 1
    return answer_step, dropped


def _warning_events(ctx: TurnContext, step: VerifiedStep | None, question: str) -> Iterator[str]:
    warning_event, _ = _apply_safety(ctx, step, question)
    if warning_event:
        yield format_event("warning", warning_event)


def _apply_safety(
    ctx: TurnContext, step: VerifiedStep | None, question: str
) -> tuple[WarningEvent | None, VerifiedStep | None]:
    """Run the UC-07 safety check once for this turn; returns a `warning`
    event if the question or step matched, plus the step -- web-restricted
    in place of its instruction if it matched (UC-07)."""
    safe_step, keywords = safety.apply_safety(step, question)
    event = WarningEvent(turn_id=ctx.turn_id, text=t("safety.banner"), keywords=keywords) if keywords else None
    return event, safe_step


def _log_dropped_step(candidate: DraftCandidate, failure: VerifyFailure) -> None:
    logger.info(
        "dropped step reason=%s source_id=%s quote=%r", failure.reason, candidate.source_id, candidate.quote
    )


def _refusal_event(ctx: TurnContext, reason: str) -> RefusalEvent:
    return RefusalEvent(turn_id=ctx.turn_id, reason=reason, text=t("refusal.default"), web_checked=ctx.web_checked)


def _step_event(ctx: TurnContext, step: VerifiedStep) -> StepEvent:
    return StepEvent(
        turn_id=ctx.turn_id, index=0, text=step.text, language=step.language,
        safety_restricted=step.safety_restricted, source=step.source,
    )


def _done_event(ctx: TurnContext, steps_shown: int, dropped_steps: int) -> DoneEvent:
    latency_ms = round((time.monotonic() - ctx.started) * 1000)
    return DoneEvent(
        turn_id=ctx.turn_id, demo_mode=config.DEMO_MODE, steps_shown=steps_shown,
        dropped_steps=dropped_steps, latency_ms=latency_ms,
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


def _error_event(ctx: TurnContext, error: AppError) -> ErrorEvent:
    retryable = error.code in {"STT_FAILED", "RATE_LIMITED", "LLM_FAILED"}
    message = t(error.message_key, **error.vars)
    return ErrorEvent(turn_id=ctx.turn_id, code=error.code, message=message, retryable=retryable)
