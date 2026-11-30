# Safety layer: checks a verified step's text/quote and the technician's
# question against the fixed data/safety_keywords.json list (UC-07). A hit
# triggers SAFETY_BANNER; a matching web-sourced step has its instruction
# replaced with WEB_SAFETY_TEXT so unverified web advice on a dangerous
# topic is never shown or spoken as an instruction.
import json
import logging
import re
import unicodedata
from functools import lru_cache
from pathlib import Path

from app import config
from app.core.messages import t
from app.schemas import VerifiedStep

logger = logging.getLogger(__name__)

# Deliberately not text_norm.normalise(): that strips Unicode combining
# marks, which destroys the Devanagari keywords (matras are category Mn,
# not \w). This keeps every character; only case and whitespace are folded.
_WHITESPACE = re.compile(r"\s+")


@lru_cache(maxsize=1)
def _keywords() -> tuple[list[str], list[str]]:
    """Load and cache data/safety_keywords.json's whole-word (Latin) and
    substring (Devanagari) lists. Crashes the caller on a missing/invalid
    file -- this must be forced at startup via load_keywords()."""
    path = Path(config.SAFETY_KEYWORDS_PATH)
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return list(data["whole_word"]), list(data["substring"])
    except Exception as exc:
        logger.critical("FATAL: %s missing or invalid", path)
        raise RuntimeError(f"FATAL: {path} missing or invalid") from exc


def load_keywords() -> None:
    """Force-load the keyword file once at startup, so a bad file fails
    the app immediately rather than on the first chat request (UC-07)."""
    _keywords()


def is_safety_topic(text: str) -> list[str]:
    """Return every fixed safety keyword found in `text`: whole-word match
    for Latin (English/Hinglish) terms, substring match for Devanagari."""
    normalised = _normalise(text)
    whole_word, substrings = _keywords()
    hits = [kw for kw in whole_word if _word_match(kw, normalised)]
    hits += [kw for kw in substrings if kw in normalised]
    return hits


def apply_safety(step: VerifiedStep | None, question: str) -> tuple[VerifiedStep | None, list[str]]:
    """Check `step` (its text + quote) and `question` against the safety
    keyword list. Returns the step -- web-restricted if it matched -- and
    the keywords matched, for the orchestrator to turn into one `safety`
    event per turn. Any exception here is treated as a match (fail safe)."""
    try:
        keywords = _dedupe(_matched_keywords(step, question))
    except Exception:
        logger.exception("apply_safety failed for question=%r; failing safe", question)
        keywords = ["safety_check_failed"]

    if not keywords:
        return step, []
    if step is not None and step.source.type == "web":
        step = _restrict_web_step(step)
    return step, keywords


def _matched_keywords(step: VerifiedStep | None, question: str) -> list[str]:
    hits = is_safety_topic(question)
    if step is not None:
        hits += is_safety_topic(f"{step.text} {step.source.quote or ''}")
    return hits


def _dedupe(keywords: list[str]) -> list[str]:
    seen: set[str] = set()
    ordered = []
    for keyword in keywords:
        if keyword not in seen:
            seen.add(keyword)
            ordered.append(keyword)
    return ordered


def _restrict_web_step(step: VerifiedStep) -> VerifiedStep:
    restricted_source = step.source.model_copy(update={"quote": None})
    return step.model_copy(update={
        "text": t("safety.web_restricted"), "source": restricted_source, "safety_restricted": True,
    })


def _word_match(keyword: str, normalised_text: str) -> bool:
    return re.search(rf"\b{re.escape(keyword)}\b", normalised_text) is not None


def _normalise(text: str) -> str:
    text = unicodedata.normalize("NFKC", text).lower()
    return _WHITESPACE.sub(" ", text).strip()
