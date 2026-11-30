# Draft step: labels this turn's sources M1..M5/W1..W3, then asks the draft
# LLM for up to 3 candidate steps, each citing a quote from one source (UC-06).
# verify.py checks the quotes; this module only builds and parses the call.
import json
from pathlib import Path

from pydantic import ValidationError

from app import config
from app.core import groq_client
from app.core.errors import AppError
from app.schemas import Chunk, DraftResult, HistoryTurn, LabeledSource, WebResult

_PROMPT_PATH = Path(__file__).resolve().parent.parent / "prompts" / "draft.txt"
_SYSTEM_PROMPT = _PROMPT_PATH.read_text(encoding="utf-8")
_SENTENCE_ENDS = (". ", "। ", "? ", "! ")  # Devanagari full stop (।) included


def build_sources(chunks: list[Chunk], web_results: list[WebResult]) -> list[LabeledSource]:
    """Label this turn's manual chunks M1..M5 and web results W1..W3 so the
    draft LLM and verify.py can both refer to a source by a short id."""
    sources = [
        LabeledSource(
            id=f"M{i + 1}", type="manual", text=chunk.text, manual_name=chunk.manual_name,
            page=chunk.page, section=chunk.section, chunk_id=chunk.id, similarity=chunk.similarity,
        )
        for i, chunk in enumerate(chunks)
    ]
    sources += [
        LabeledSource(id=web.id, type="web", text=web.content, title=web.title, url=web.url, domain=web.domain)
        for web in web_results
    ]
    return sources


def draft_steps(
    question: str,
    history: list[HistoryTurn],
    sources: list[LabeledSource],
    preferred_language: str | None = None,
) -> DraftResult:
    """Ask GROQ_DRAFT_MODEL for up to 3 cited candidate steps. Retries once
    on invalid JSON with an added instruction; raises AppError(LLM_FAILED)
    if both attempts fail to parse (UC-06)."""
    user_prompt = _build_user_prompt(question, history, sources, preferred_language)
    result = _try_parse(groq_client.draft_completion(_SYSTEM_PROMPT, user_prompt))
    if result is not None:
        return result

    retry_prompt = f"{user_prompt}\n\nReturn valid JSON only."
    result = _try_parse(groq_client.draft_completion(_SYSTEM_PROMPT, retry_prompt))
    if result is not None:
        return result
    raise AppError("LLM_FAILED", 200, "error.LLM_FAILED")


def _try_parse(raw: str) -> DraftResult | None:
    try:
        result = DraftResult.model_validate(json.loads(raw))
    except (json.JSONDecodeError, ValidationError):
        return None
    for candidate in result.steps:
        candidate.text = _truncate_step_text(candidate.text)
    return result


def _truncate_step_text(text: str) -> str:
    """A candidate step over DRAFT_STEP_MAX_CHARS is cut at the last
    sentence boundary before the limit, with an ellipsis appended, so a
    runaway LLM step never floods the StepCard (UC-08 edge case 6)."""
    if len(text) <= config.DRAFT_STEP_MAX_CHARS:
        return text
    window = text[: config.DRAFT_STEP_MAX_CHARS]
    boundary = max(window.rfind(end) for end in _SENTENCE_ENDS)
    cut = window[: boundary + 1] if boundary > 0 else window
    return cut.rstrip() + "…"


def _build_user_prompt(
    question: str,
    history: list[HistoryTurn],
    sources: list[LabeledSource],
    preferred_language: str | None = None,
) -> str:
    lines = [f"Technician's latest message: {question}"]
    # Only a tiebreaker: draft.txt's rule that the reply follows the LATEST
    # message's language must keep winning, so mid-session switching works.
    if preferred_language:
        lines.append(
            "Technician's preferred language (use ONLY if the latest message's "
            f"language is unclear): {preferred_language}"
        )
    recent = _history_text(history)
    if recent:
        lines.append(f"Recent turns:\n{recent}")
    lines.append("Sources:\n" + "\n\n".join(_source_block(s) for s in sources))
    return "\n\n".join(lines)


def _source_block(source: LabeledSource) -> str:
    label = source.manual_name if source.type == "manual" else source.title
    return f"[{source.id}] ({source.type}: {label})\n{source.text}"


def _history_text(history: list[HistoryTurn]) -> str:
    return "\n".join(f"{turn.role}: {turn.text}" for turn in history)
