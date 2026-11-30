# Typed request/event/response shapes shared between routes and pipeline steps.
# Mirrored (by hand) in frontend/lib/types.ts -- keep the two in sync.
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


# The Part 0 "Language tags" list: the languages a step can be written in.
LangTag = Literal["hi", "hi-Latn", "en", "bn", "ta", "te", "mr", "kn", "ml", "gu", "pa", "or", "other"]


class HistoryTurn(BaseModel):
    """One prior turn of the conversation, as sent back by the client.
    `outcome` is set on assistant turns only; UC-11 reads the last one to
    never ask two follow-up questions in a row."""

    role: Literal["technician", "assistant"]
    text: str
    outcome: Literal["step", "followup", "refusal", "resolved"] | None = None
    demo_entry_id: str | None = None


class ChatRequest(BaseModel):
    """Validated form fields for POST /chat, after multipart parsing.
    `preferred_language` comes from the signed-in technician's profile and is
    only a hint to the draft LLM; the reply still follows the latest message."""

    session_id: str
    company: str = "demo"
    text: str | None = None
    history: list[HistoryTurn] = Field(default_factory=list)
    preferred_language: LangTag | None = None


class TranscribeResult(BaseModel):
    """Output of the STT step: the transcript plus signals used to detect
    silence or hallucinated output."""

    transcript: str
    language: str | None
    is_empty: bool


class Entities(BaseModel):
    """Model number and/or error code pulled out of a turn (UC-03), plus the
    Chroma `where` filter they produce. `source` says whether they came from
    this turn or were carried forward from history; "none" means neither."""

    model_config = ConfigDict(protected_namespaces=())  # `model` is a spec field name, not a BaseModel method

    model: str | None = None
    model_known: bool = False
    error_code: str | None = None
    source: Literal["turn", "history", "none"] = "none"
    # Internal filter shape for Chroma; never sent to the client (UC-08 A.2).
    where: dict | None = Field(default=None, exclude=True)
    all_codes: list[str] = Field(default_factory=list)


class RewriteResult(BaseModel):
    """Output of rewrite_query(): English search keywords plus whether the
    LLM call failed and the original text was used instead (UC-04)."""

    keywords: str
    used_fallback: bool


class Chunk(BaseModel):
    """One manual passage returned by Chroma, with its similarity to the
    query (UC-04)."""

    id: str
    text: str
    manual_name: str
    page: int | None = None
    section: str | None = None
    similarity: float


FilterUsed = Literal["model+code", "code", "model", "unfiltered_fallback", "none"]


class RetrievalResult(BaseModel):
    """Output of the UC-04 retrieve step: ranked manual chunks plus the
    signals used to decide whether retrieval is weak enough to need the
    UC-05 web fallback."""

    keywords: str
    chunks: list[Chunk] = Field(default_factory=list)
    best_sim: float = 0.0
    weak: bool = True
    filter_used: FilterUsed = "none"
    rewrite_fallback: bool = False
    collection_count: int = 0


class WebResult(BaseModel):
    """One kept, deduplicated web result from the UC-05 Tavily fallback."""

    id: str
    title: str
    url: str
    domain: str
    content: str


class WebSearchResult(BaseModel):
    """Output of the UC-05 web search step: kept results plus whether the
    Tavily call itself succeeded, for the meta_update event below."""

    results: list[WebResult] = Field(default_factory=list)
    used: bool = False
    error: str | None = None


class DraftCandidate(BaseModel):
    """One candidate step as written by the draft LLM (UC-06), before its
    quote has been checked against the cited source."""

    text: str
    quote: str
    source_id: str


class DraftResult(BaseModel):
    """Parsed output of the UC-06 draft call: up to 3 candidate steps, or a
    signal that the turn needs a followup question or is already resolved."""

    language: str = "en"
    steps: list[DraftCandidate] = Field(default_factory=list)
    resolved: bool = False
    needs_followup: bool = False
    followup_question: str | None = None


SourceType = Literal["manual", "web"]


class LabeledSource(BaseModel):
    """One manual chunk or web result, labelled M1..M5 / W1..W3 for this turn
    so the draft LLM and verify.py can both refer to it by a short id (UC-06)."""

    id: str
    type: SourceType
    text: str
    manual_name: str | None = None
    page: int | None = None
    section: str | None = None
    chunk_id: str | None = None
    similarity: float | None = None
    title: str | None = None
    url: str | None = None
    domain: str | None = None


class ManualSource(BaseModel):
    """Citation for a step drawn from the company manual (UC-06): enough
    for the frontend's CitationCard (manual name, page, section, quote)."""

    type: Literal["manual"] = "manual"
    manual_id: str | None = None
    manual_name: str | None = None
    page: int | None = None
    section: str | None = None
    chunk_id: str | None = None
    quote: str
    similarity: float | None = None


class WebSource(BaseModel):
    """Citation for a step drawn from a UC-05 web result: enough for the
    frontend's WebSourceCard. `quote` is null once UC-07 safety-restricts
    the step, so no unverified web text is ever displayed."""

    type: Literal["web"] = "web"
    title: str | None = None
    url: str | None = None
    domain: str | None = None
    quote: str | None = None


StepSource = ManualSource | WebSource


class VerifiedStep(BaseModel):
    """A draft candidate whose quote was confirmed (fuzzily, after
    normalisation) to appear in its cited source (UC-06); ready to stream.
    `safety_restricted` is set by the UC-07 safety layer, never by verify.py."""

    text: str
    source: StepSource
    language: str
    safety_restricted: bool = False


class StepEvent(BaseModel):
    """SSE event carrying this turn's one verified, citable step (UC-06/07),
    with the `ManualSource`/`WebSource` citation the StepCard renders (UC-08)."""

    type: Literal["step"] = "step"
    turn_id: str
    index: int = 0
    text: str
    language: str
    safety_restricted: bool
    source: StepSource


class WarningEvent(BaseModel):
    """`warning` SSE event, shown at most once per turn before the first
    event a safety-keyword hit affects (UC-07). `text` is fixed locale text
    (the banner), never LLM-written."""

    type: Literal["safety"] = "safety"
    turn_id: str
    text: str
    keywords: list[str]


class FollowupEvent(BaseModel):
    """SSE event asking the technician one clarifying question (UC-06/11),
    emitted when the model/error code are both unknown and sources don't
    clearly match."""

    type: Literal["followup"] = "followup"
    turn_id: str
    question: str


class RefusalEvent(BaseModel):
    """SSE event for an honest refusal (UC-06/12): no verified step could be
    produced this turn. `text` is fixed locale text, never LLM-written."""

    type: Literal["refusal"] = "refusal"
    turn_id: str
    reason: str
    text: str
    web_checked: bool = False


class ResolvedEvent(BaseModel):
    """SSE event for a turn the technician reports as fixed (UC-10). `text`
    is fixed locale text, never LLM-written."""

    type: Literal["resolved"] = "resolved"
    turn_id: str
    text: str


class MetaEvent(BaseModel):
    """First SSE event of a turn: what the technician said (voice or text),
    any model/error-code entities extracted from it (UC-03), and the mode
    flags the frontend needs to render the turn correctly (UC-08)."""

    type: Literal["meta"] = "meta"
    turn_id: str
    session_id: str
    demo_mode: bool
    demo_fallback: bool = False
    demo_entry_id: str | None = None
    input_mode: Literal["voice", "text"] = "text"
    transcript: str
    stt_language: str | None = None
    entities: Entities = Field(default_factory=Entities)
    web_enabled: bool = False


class MetaUpdateEvent(BaseModel):
    """Follow-up SSE event(s) sent after UC-04 retrieval and/or the UC-05
    web fallback. Fields may arrive split across up to two of these per
    turn; the client merges them (all optional except turn_id)."""

    type: Literal["meta_update"] = "meta_update"
    turn_id: str
    keywords: str | None = None
    rewrite_fallback: bool | None = None
    filter_used: FilterUsed | None = None
    best_sim: float | None = None
    web_used: bool | None = None
    web_error: str | None = None
    language: str | None = None


class ErrorEvent(BaseModel):
    """SSE event used when a turn cannot continue after streaming has started."""

    type: Literal["error"] = "error"
    turn_id: str
    code: str
    message: str
    retryable: bool = False


class DoneEvent(BaseModel):
    """Terminal SSE event, always sent last on success (UC-08)."""

    type: Literal["done"] = "done"
    turn_id: str
    demo_mode: bool
    steps_shown: int = 0
    dropped_steps: int = 0
    latency_ms: int = 0


class ErrorBody(BaseModel):
    """The `error` object inside every non-streaming error response (A.5)."""

    code: str
    message: str
    retryable: bool = False


class ErrorResponse(BaseModel):
    """JSON body of every non-streaming error, on all three endpoints (A.5)."""

    error: ErrorBody
    demo_mode: bool


# --- UC-14: ingest pipeline internals (never leave the server) ---------------
# Plain dataclasses per Appendix C.2's "if time is short" allowance: these
# flow only between parser.py / chunker.py / metadata.py / indexer.py.


@dataclass
class ParsedPage:
    """One page of a parsed PDF (UC-14): its extracted text, whether it had
    too little text to count as real content, and its resolved section
    heading (from the TOC, or a heuristic last-line guess)."""

    page: int
    text: str
    image_only: bool
    section: str = ""


@dataclass
class ParsedPdf:
    """Output of `parser.parse_pdf()` (UC-14): every page plus the
    document's table of contents and title, for `metadata.py`/`chunker.py`."""

    pages: list[ParsedPage]
    page_count: int
    toc: list[tuple[int, str, int]] = field(default_factory=list)
    title: str | None = None


@dataclass
class RawChunk:
    """One chunk of page text before metadata tagging (UC-14): what
    `chunker.py` produces and `metadata.py` turns into a `ChunkRecord`."""

    page: int
    section: str
    chunk_index: int
    text: str


@dataclass
class ChunkRecord:
    """One chunk ready for `collection.upsert()` (UC-14): its Chroma id and
    text, plus the metadata dict built by `metadata.py` (page, section,
    models, `ec_*`/`m_*` tags)."""

    id: str
    text: str
    metadata: dict[str, str | int | bool]


class IngestResponse(BaseModel):
    """JSON body of `POST /ingest` on success (A.6), both for a newly
    indexed manual (`201`) and a duplicate (`200`)."""

    status: Literal["indexed", "duplicate"]
    manual_id: str
    manual_name: str
    company: str
    collection: str
    pages: int
    pages_indexed: int
    chunks: int
    models: list[str] = Field(default_factory=list)
    error_codes_found: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    took_ms: int
    demo_mode: bool


class CheckManualRequest(BaseModel):
    """JSON body of `POST /check-manual` (A.7, UC-15)."""

    company: str = "demo"
    claim: str
    quote: str | None = None
    locale: str = "en"


class Citation(BaseModel):
    """The matched chunk in a `/check-manual` response, when supported or
    related (UC-15)."""

    manual_id: str | None = None
    manual_name: str | None = None
    page: int | None = None
    section: str | None = None
    chunk_id: str | None = None
    quote: str
    similarity: float | None = None
    match_score: int


class Candidate(BaseModel):
    """One of the top candidate chunks returned alongside a `/check-manual`
    citation, so a client can see what else came close (UC-15)."""

    manual_name: str | None = None
    page: int | None = None
    chunk_id: str | None = None
    similarity: float | None = None


class CheckManualResponse(BaseModel):
    """JSON body of `POST /check-manual` (A.7, UC-15)."""

    supported: bool
    match_type: Literal["exact_quote", "related", "none"]
    citation: Citation | None = None
    candidates: list[Candidate] = Field(default_factory=list)
    demo_mode: bool


# --- UC-16: DEMO_MODE cache ----------------------------------------------------


class DemoCacheEvent(BaseModel):
    """One recorded SSE event inside a demo cache entry (Appendix B)."""

    event: str
    data: dict = Field(default_factory=dict)


class DemoCacheEntry(BaseModel):
    """One scripted demo conversation turn (Appendix B): its match phrases,
    the error code it answers (if any), and its recorded SSE events."""

    id: str
    after: str | None = None
    code: str | None = None
    match_phrases: list[str]
    expected_outcome: str
    events: list[DemoCacheEvent]


class DemoCache(BaseModel):
    """`data/demo_cache.json`, loaded once at startup (UC-16, Appendix B)."""

    version: int
    generated_at: str
    index_built_at: str | None = None
    company: str = "demo"
    entries: list[DemoCacheEntry] = Field(default_factory=list)


# --- accounts: signup, login, onboarding, profile -----------------------------
# Not in Appendix C; see login.md. Mirrored in frontend/lib/types.ts.


class SignupRequest(BaseModel):
    """JSON body of POST /auth/signup."""

    email: str
    password: str


class LoginRequest(BaseModel):
    """JSON body of POST /auth/login."""

    email: str
    password: str


class ProfileUpdateRequest(BaseModel):
    """JSON body of PUT /auth/me: the onboarding answers. Validated in the
    route against the name/age/language limits in config.py."""

    name: str
    age: int
    preferred_language: LangTag
    other_languages: list[LangTag] = Field(default_factory=list)


class Technician(BaseModel):
    """One technician as the client may see them. Deliberately has no
    password_hash field, so a hash can never leak into a response."""

    id: str
    email: str
    name: str | None = None
    age: int | None = None
    preferred_language: LangTag | None = None
    other_languages: list[LangTag] = Field(default_factory=list)
    onboarded: bool = False


class AuthResponse(BaseModel):
    """Body of POST /auth/signup and /auth/login: the session token plus the
    profile, so the client needs no second call to decide where to go next."""

    token: str
    expires_at: str
    technician: Technician
    demo_mode: bool


class LogoutResponse(BaseModel):
    """Body of POST /auth/logout. `ok` is true even for an already-revoked
    token, so a stale client can always reach a clean logged-out state."""

    ok: bool
    demo_mode: bool
