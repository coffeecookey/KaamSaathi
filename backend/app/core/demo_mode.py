# DEMO_MODE replay step: loads data/demo_cache.json and matches typed text
# against its scripted questions to replay a cached, real-pipeline answer
# with no LLM calls (UC-16).
import json
import logging
import time
import uuid
from collections.abc import Iterator
from pathlib import Path

from rapidfuzz import fuzz

from app import config
from app.core.messages import t
from app.core.sse import format_event
from app.core.text_norm import normalise
from app.pipeline.extract import extract_entities
from app.schemas import (
    DemoCache,
    DemoCacheEntry,
    DoneEvent,
    ErrorEvent,
    Entities,
    FollowupEvent,
    HistoryTurn,
    MetaEvent,
    MetaUpdateEvent,
    RefusalEvent,
    ResolvedEvent,
    StepEvent,
    WarningEvent,
)

logger = logging.getLogger(__name__)

_EVENT_MODELS = {
    "meta": MetaEvent, "meta_update": MetaUpdateEvent, "warning": WarningEvent, "step": StepEvent,
    "followup": FollowupEvent, "refusal": RefusalEvent, "resolved": ResolvedEvent, "done": DoneEvent,
}
_STEP_LIKE_EVENTS = {"step", "followup", "refusal", "resolved"}

_cache: DemoCache | None = None


def load_cache() -> None:
    """Load data/demo_cache.json once at startup. A missing or invalid file
    is logged and leaves the cache empty, so every demo turn just misses
    (UC-16 edge case 3) instead of crashing the app."""
    global _cache
    path = Path(config.DEMO_CACHE_PATH)
    try:
        _cache = DemoCache.model_validate(json.loads(path.read_text(encoding="utf-8")))
    except (OSError, ValueError) as exc:
        logger.warning("WARN: demo cache missing or invalid (%s)", exc)
        _cache = None


def run_demo_turn(session_id: str, text: str | None, history: list[HistoryTurn], is_voice: bool) -> Iterator[str]:
    """UC-16: replay a cached answer for `text`, or stream the
    `demo_not_cached` refusal. Voice is unavailable in demo mode (no
    Whisper without a key)."""
    turn_id = uuid.uuid4().hex
    if is_voice:
        yield from _voice_unavailable(turn_id, session_id)
        return
    entry = match_demo(text or "", history)
    if entry is not None:
        yield from replay(entry, session_id)
        return
    yield from _miss(turn_id, session_id, text or "", history)


def match_demo(text: str, history: list[HistoryTurn]) -> DemoCacheEntry | None:
    """Best cache entry for `text` (UC-16 step 5 / 0b.10): scored by
    token_set_ratio against each entry's match_phrases, gated by a shared-
    word minimum and an error-code match, preferring the entry whose
    `after` follows the previous turn."""
    if _cache is None or not text.strip():
        return None
    normalised = normalise(text)
    code = extract_entities(text, [], known_models=[]).error_code
    scored = [(entry, score) for entry in _cache.entries if (score := _entry_score(normalised, code, entry)) is not None]
    if not scored:
        return None
    previous_id = _previous_demo_entry_id(history)
    preferred = [pair for pair in scored if pair[0].after == previous_id]
    pool = preferred or [pair for pair in scored if pair[0].after is None] or scored
    return max(pool, key=lambda pair: pair[1])[0]


def _entry_score(normalised_text: str, code: str | None, entry: DemoCacheEntry) -> int | None:
    if code and code != entry.code:
        return None
    text_words = set(normalised_text.split())
    best = 0
    for phrase in entry.match_phrases:
        normalised_phrase = normalise(phrase)
        if len(text_words & set(normalised_phrase.split())) < config.DEMO_MIN_SHARED_WORDS:
            continue
        best = max(best, fuzz.token_set_ratio(normalised_text, normalised_phrase))
    return best if best >= config.DEMO_MATCH_MIN else None


def _previous_demo_entry_id(history: list[HistoryTurn]) -> str | None:
    return history[-1].demo_entry_id if history else None


def replay(entry: DemoCacheEntry, session_id: str) -> Iterator[str]:
    """Replay a cache entry's recorded events with a fresh turn_id (and the
    live request's session_id), forcing `demo_mode: true` and pausing
    before the step-like event (UC-16 step 6)."""
    turn_id = uuid.uuid4().hex
    for event in entry.events:
        data = {**event.data, "turn_id": turn_id}
        if event.event in ("meta", "done"):
            data["demo_mode"] = True
        if event.event == "meta":
            data["demo_entry_id"] = entry.id
            data["session_id"] = session_id
        if event.event in _STEP_LIKE_EVENTS:
            time.sleep(config.DEMO_STEP_DELAY_S)
        yield format_event(event.event, _EVENT_MODELS[event.event].model_validate(data))


def _voice_unavailable(turn_id: str, session_id: str) -> Iterator[str]:
    yield format_event("meta", MetaEvent(
        turn_id=turn_id, session_id=session_id, demo_mode=True, input_mode="voice", transcript="", entities=Entities(),
    ))
    yield format_event("error", ErrorEvent(turn_id=turn_id, code="STT_UNAVAILABLE", message=t("error.STT_UNAVAILABLE"), retryable=False))


def _miss(turn_id: str, session_id: str, text: str, history: list[HistoryTurn]) -> Iterator[str]:
    entities = extract_entities(text, history, known_models=[])
    yield format_event("meta", MetaEvent(
        turn_id=turn_id, session_id=session_id, demo_mode=True, input_mode="text", transcript=text, entities=entities,
    ))
    yield format_event("refusal", RefusalEvent(
        turn_id=turn_id, reason="demo_not_cached", text=t("refusal.demoNotCached"), web_checked=False,
    ))
    yield format_event("done", DoneEvent(turn_id=turn_id, demo_mode=True, steps_shown=0, dropped_steps=0, latency_ms=0))
