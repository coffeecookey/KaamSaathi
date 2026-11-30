# Query rewrite step: turns the technician's message into short English
# search keywords for retrieval (UC-04). Falls back to the original text
# (e5 is multilingual) if the Groq call fails or returns something unusable.
from pathlib import Path

from app import config
from app.core import groq_client
from app.schemas import Entities, HistoryTurn, RewriteResult

_PROMPT_PATH = Path(__file__).resolve().parent.parent / "prompts" / "rewrite.txt"
_SYSTEM_PROMPT = _PROMPT_PATH.read_text(encoding="utf-8")


def rewrite_query(text: str, history: list[HistoryTurn], entities: Entities) -> RewriteResult:
    """Rewrite the technician's message into 1-25 English keywords for
    retrieval, using the last few turns and any known entities for context."""
    user_prompt = _build_user_prompt(text, history, entities)
    keywords = groq_client.rewrite_keywords(_SYSTEM_PROMPT, user_prompt)
    if keywords and _is_usable(keywords):
        return RewriteResult(keywords=keywords.strip(), used_fallback=False)
    return RewriteResult(keywords=text, used_fallback=True)


def _is_usable(keywords: str) -> bool:
    word_count = len(keywords.split())
    return 1 <= word_count <= config.REWRITE_MAX_KEYWORDS


def _build_user_prompt(text: str, history: list[HistoryTurn], entities: Entities) -> str:
    lines = [f"Current message: {text}"]
    if entities.model:
        lines.append(f"Model: {entities.model}")
    if entities.error_code:
        lines.append(f"Error code: {entities.error_code}")
    recent = _recent_turns_text(history)
    if recent:
        lines.append(f"Recent turns:\n{recent}")
    return "\n".join(lines)


def _recent_turns_text(history: list[HistoryTurn]) -> str:
    recent = history[-(2 * config.REWRITE_HISTORY_TURNS) :]
    return "\n".join(f"{turn.role}: {turn.text}" for turn in recent)
