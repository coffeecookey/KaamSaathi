# Verify step: confirms a draft candidate's quote really appears (fuzzily,
# after normalisation) in its cited source, so only real manual/web text is
# ever shown to the technician (UC-06). Never trusts the draft LLM's claim.
import re
import unicodedata
from dataclasses import dataclass

from rapidfuzz import fuzz

from app import config
from app.pipeline import retrieve
from app.pipeline.extract import extract_entities
from app.schemas import (
    Candidate,
    CheckManualResponse,
    Chunk,
    Citation,
    DraftCandidate,
    LabeledSource,
    ManualSource,
    StepSource,
    VerifiedStep,
    WebSource,
)

_CURLY_QUOTES = str.maketrans({
    "‘": "'", "’": "'", "‚": "'", "‛": "'",
    "“": '"', "”": '"', "„": '"', "‟": '"',
})
_DASHES = str.maketrans({c: "-" for c in "‐‑‒–—―−"})
_SOFT_HYPHEN = "­"
_BULLET_LINE = re.compile(r"(?m)^[ \t]*[•▪●◦\-]\s*")
_LINE_BREAK_HYPHEN = re.compile(r"-\n")
_WHITESPACE = re.compile(r"\s+")


@dataclass
class VerifyFailure:
    """Why a candidate was dropped (UC-06); logged, never shown to the technician."""

    reason: str  # "unknown_source" | "quote_length" | "quote_mismatch"


def verify_step(
    candidate: DraftCandidate, sources: list[LabeledSource], language: str
) -> VerifiedStep | VerifyFailure:
    """Check `candidate.quote` against its cited source's text. Returns the
    ready-to-stream step on success, or the reason it was dropped (UC-06)."""
    source = _find_source(candidate.source_id, sources)
    if source is None:
        return VerifyFailure("unknown_source")

    normalised_quote = _normalise(candidate.quote)
    if not _is_valid_length(normalised_quote):
        return VerifyFailure("quote_length")

    normalised_source = _normalise(source.text)
    if fuzz.partial_ratio(normalised_quote, normalised_source) < config.QUOTE_FUZZY_MIN_RATIO:
        return VerifyFailure("quote_mismatch")

    quote_display = _matched_substring(normalised_quote, normalised_source)
    return VerifiedStep(text=candidate.text, source=_to_step_source(source, quote_display), language=language)


def _is_valid_length(normalised_quote: str) -> bool:
    in_range = config.QUOTE_MIN_CHARS <= len(normalised_quote) <= config.QUOTE_MAX_CHARS
    return in_range and len(normalised_quote.split()) >= config.QUOTE_MIN_WORDS


def _find_source(source_id: str, sources: list[LabeledSource]) -> LabeledSource | None:
    return next((s for s in sources if s.id == source_id), None)


def _matched_substring(normalised_quote: str, normalised_source: str) -> str:
    alignment = fuzz.partial_ratio_alignment(normalised_quote, normalised_source)
    return normalised_source[alignment.dest_start : alignment.dest_end]


def _to_step_source(source: LabeledSource, quote: str) -> StepSource:
    """Build the StepEvent citation: a ManualSource (manual name, page,
    section, chunk id, similarity) or a WebSource (title, domain, URL),
    both carrying the verified quote."""
    if source.type == "manual":
        manual_id = source.chunk_id.split(":")[0] if source.chunk_id else None
        return ManualSource(
            manual_id=manual_id, manual_name=source.manual_name, page=source.page, section=source.section,
            chunk_id=source.chunk_id, quote=quote, similarity=source.similarity,
        )
    return WebSource(title=source.title, url=source.url, domain=source.domain, quote=quote)


def check_claim(company: str, claim: str, quote: str | None) -> CheckManualResponse:
    """UC-15: is `claim` (or `quote`, if given) supported by the company's
    manual? Retrieves the top chunks for the claim/quote (no LLM rewrite)
    and fuzzy-matches the text to verify against each one."""
    entities = extract_entities(claim, [], known_models=[])
    chunks = retrieve.retrieve_by_text(company, quote or claim, entities.where)
    text = _normalise(quote or claim)
    scored = sorted(chunks, key=lambda c: fuzz.partial_ratio(text, _normalise(c.text)), reverse=True)
    return CheckManualResponse(
        **_match_result(text, scored),
        candidates=[_to_candidate(c) for c in scored[: config.CHECK_MANUAL_CANDIDATES]],
        demo_mode=config.DEMO_MODE,
    )


def _match_result(text: str, scored: list[Chunk]) -> dict:
    if not scored:
        return {"supported": False, "match_type": "none", "citation": None}
    best = scored[0]
    score = fuzz.partial_ratio(text, _normalise(best.text))
    if score >= config.QUOTE_FUZZY_MIN_RATIO:
        quote_display = _matched_substring(text, _normalise(best.text))
        return {"supported": True, "match_type": "exact_quote", "citation": _to_citation(best, quote_display, score)}
    if best.similarity >= config.WEAK_SIM_THRESHOLD:
        nearest = best.text[: config.QUOTE_MAX_CHARS]
        return {"supported": False, "match_type": "related", "citation": _to_citation(best, nearest, score)}
    return {"supported": False, "match_type": "none", "citation": None}


def _to_citation(chunk: Chunk, quote: str, score: int) -> Citation:
    return Citation(
        manual_id=chunk.id.split(":")[0], manual_name=chunk.manual_name, page=chunk.page, section=chunk.section,
        chunk_id=chunk.id, quote=quote, similarity=chunk.similarity, match_score=round(score),
    )


def _to_candidate(chunk: Chunk) -> Candidate:
    return Candidate(manual_name=chunk.manual_name, page=chunk.page, chunk_id=chunk.id, similarity=chunk.similarity)


def _normalise(text: str) -> str:
    """UC-06 quote-matching normalisation: NFKC, lowercase, curly quotes and
    dash variants folded to straight equivalents, soft hyphens and
    line-break hyphenation removed, bullet markers stripped, whitespace
    collapsed. Distinct from text_norm.normalise(), which is for STT checks."""
    text = unicodedata.normalize("NFKC", text).lower()
    text = text.translate(_CURLY_QUOTES).translate(_DASHES)
    text = text.replace(_SOFT_HYPHEN, "")
    text = _LINE_BREAK_HYPHEN.sub("", text)
    text = _BULLET_LINE.sub("", text)
    return _WHITESPACE.sub(" ", text).strip()
