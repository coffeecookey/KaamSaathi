# Entity extraction step: pulls an AC model number and/or error code out of
# the technician's text with loose regexes, for use as a Chroma metadata
# filter. Never blocks the pipeline -- any failure means an unfiltered search.
import logging
import re

from rapidfuzz import fuzz

from app import config
from app.core import text_norm
from app.schemas import Entities, HistoryTurn

logger = logging.getLogger(__name__)

# (?<!...) keeps "PCB"/"error" etc. from matching a bare letter; (?!\d) and
# the follow-up letter check in _is_code_like keep "H2O" from matching "H2".
_CODE_LETTERS = r"(CH|EC|E|F|H|P|U|L)"
ERROR_CODE_PATTERN = re.compile(rf"(?<![A-Za-z]){_CODE_LETTERS}[\s\-.:]*0*(\d{{1,2}})(?!\d)", re.IGNORECASE)
TRIGGER_WORD_PATTERN = re.compile(r"error|code|err|एरर|कोड|aa raha|dikha|blink", re.IGNORECASE)
MODEL_TOKEN_PATTERN = re.compile(
    rf"(?<![A-Z0-9\-/])[A-Z0-9\-/]{{{config.MODEL_TOKEN_MIN_LEN},{config.MODEL_TOKEN_MAX_LEN}}}(?![A-Z0-9\-/])"
)
UNIT_PATTERNS = (re.compile(r"^\d+(V|HZ|W|TON|KW|A)$"), re.compile(r"^R\d{2,3}A?$"))

_NUMBER_WORDS = {
    "zero": "0", "one": "1", "two": "2", "three": "3", "four": "4", "for": "4",
    "five": "5", "six": "6", "seven": "7", "eight": "8", "nine": "9", "ten": "10",
    "eleven": "11", "twelve": "12", "thirteen": "13", "fourteen": "14", "fifteen": "15",
    "sixteen": "16", "seventeen": "17", "eighteen": "18", "nineteen": "19", "twenty": "20",
    "ek": "1", "do": "2", "teen": "3", "char": "4", "chaar": "4", "paanch": "5",
    "chhe": "6", "chhah": "6", "saat": "7", "aath": "8", "nau": "9", "das": "10",
    "एक": "1", "दो": "2", "तीन": "3", "चार": "4", "पांच": "5", "पाँच": "5",
    "छह": "6", "सात": "7", "आठ": "8", "नौ": "9", "दस": "10",
}
_NUMBER_WORD_ALTERNATION = "|".join(sorted(_NUMBER_WORDS, key=len, reverse=True))
NUMBER_AFTER_CODE_PATTERN = re.compile(
    rf"(?<![A-Za-z]){_CODE_LETTERS}[\s\-.:]*\b({_NUMBER_WORD_ALTERNATION})\b", re.IGNORECASE
)


def extract_entities(text: str, history: list[HistoryTurn], known_models: list[str]) -> Entities:
    """Pull a model number and/or error code out of `text`, falling back to
    the most recent mention in `history` if this turn has neither. Never
    raises; any failure is logged and treated as no entities (UC-03)."""
    try:
        entities = _extract_from_text(text, known_models)
        if entities.source == "none":
            entities = _carry_forward_from_history(history, known_models)
        return entities
    except Exception:
        logger.exception("extract_entities failed for text=%r", text)
        return Entities()


def _extract_from_text(text: str, known_models: list[str]) -> Entities:
    canonical = _canonicalise(text)
    error_code, all_codes = _extract_error_code(canonical)
    model, model_known = _extract_model(canonical.upper(), known_models)
    if error_code is None and model is None:
        return Entities(all_codes=all_codes)
    return Entities(
        model=model,
        model_known=model_known,
        error_code=error_code,
        source="turn",
        where=_build_where(error_code, model, model_known),
        all_codes=all_codes,
    )


def _canonicalise(text: str) -> str:
    canonical = text_norm.canonicalise_codes(text)

    def _sub(match: re.Match) -> str:
        return f"{match.group(1)}{_NUMBER_WORDS[match.group(2).lower()]}"

    return NUMBER_AFTER_CODE_PATTERN.sub(_sub, canonical)


def _extract_error_code(text: str) -> tuple[str | None, list[str]]:
    matches = [m for m in ERROR_CODE_PATTERN.finditer(text) if not _is_code_like(text, m)]
    if not matches:
        return None, []
    all_codes = [_canonical_code(m) for m in matches]
    return _pick_winning_code(text, matches), all_codes


def _is_code_like(text: str, match: re.Match) -> bool:
    """False positive guard for things like "H2O": a code match must not be
    immediately followed by another letter."""
    end = match.end(2)
    return end < len(text) and text[end].isalpha()


def _canonical_code(match: re.Match) -> str:
    return f"{match.group(1).upper()}{int(match.group(2))}"


def _pick_winning_code(text: str, matches: list[re.Match]) -> str:
    for match in matches:
        start = max(0, match.start() - config.ERROR_CODE_TRIGGER_WINDOW_CHARS)
        if TRIGGER_WORD_PATTERN.search(text[start : match.start()]):
            return _canonical_code(match)
    return _canonical_code(matches[-1])


def find_error_codes(text: str) -> list[str]:
    """All distinct canonical error codes mentioned in `text` (UC-14 chunk
    tagging), e.g. "E4: Indoor coil sensor fault" -> ["E4"]. Reuses the same
    regex and canonicaliser as turn-level extraction."""
    canonical = _canonicalise(text)
    matches = [m for m in ERROR_CODE_PATTERN.finditer(canonical) if not _is_code_like(canonical, m)]
    return sorted({_canonical_code(m) for m in matches})


def find_model_tokens(text: str) -> list[str]:
    """All distinct model-number-shaped tokens in `text` (UC-14 manual
    metadata), excluding the same false positives (units, error codes) as
    turn-level extraction."""
    tokens = set()
    for match in MODEL_TOKEN_PATTERN.finditer(text.upper()):
        token = match.group(0)
        if not _is_excluded_token(token):
            tokens.add(token)
    return sorted(tokens)


def _extract_model(text_upper: str, known_models: list[str]) -> tuple[str | None, bool]:
    for match in MODEL_TOKEN_PATTERN.finditer(text_upper):
        token = match.group(0)
        if _is_excluded_token(token):
            continue
        known = _fuzzy_match_known_model(token, known_models)
        return (known, True) if known else (token, False)
    return None, False


def _is_excluded_token(token: str) -> bool:
    if not re.search(r"[A-Z]", token) or not re.search(r"\d", token):
        return True
    if any(pattern.match(token) for pattern in UNIT_PATTERNS):
        return True
    return bool(ERROR_CODE_PATTERN.fullmatch(token))


def _fuzzy_match_known_model(token: str, known_models: list[str]) -> str | None:
    stripped_token = re.sub(r"[-/]", "", token)
    best_model, best_ratio = None, 0.0
    for known in known_models:
        ratio = fuzz.ratio(stripped_token, re.sub(r"[-/]", "", known.upper()))
        if ratio > best_ratio:
            best_model, best_ratio = known, ratio
    return best_model if best_ratio >= config.MODEL_FUZZY_MATCH_RATIO else None


def _build_where(error_code: str | None, model: str | None, model_known: bool) -> dict | None:
    parts = []
    if error_code:
        parts.append({f"ec_{error_code}": True})
    if model and model_known:
        slug = re.sub(r"[^A-Za-z0-9]", "", model)
        parts.append({f"m_{slug}": True})
    if len(parts) == 2:
        return {"$and": parts}
    return parts[0] if parts else None


def _carry_forward_from_history(history: list[HistoryTurn], known_models: list[str]) -> Entities:
    for turn in reversed(history):
        if turn.role != "technician":
            continue
        found = _extract_from_text(turn.text, known_models)
        if found.source == "turn":
            return found.model_copy(update={"source": "history"})
    return Entities()
