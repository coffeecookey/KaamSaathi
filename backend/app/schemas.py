# Typed request/event/response shapes shared between routes and pipeline steps.
# Mirrored (by hand) in frontend/lib/types.ts -- keep the two in sync.
from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class HistoryTurn(BaseModel):
    """One prior turn of the conversation, as sent back by the client."""

    role: Literal["technician", "assistant"]
    text: str


class ChatRequest(BaseModel):
    """Validated form fields for POST /chat, after multipart parsing."""

    session_id: str
    company: str = "demo"
    text: str | None = None
    history: list[HistoryTurn] = Field(default_factory=list)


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
    where: dict | None = None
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


class RetrieveMeta(BaseModel):
    """Debug signals from the UC-04 retrieve step; shown as a dev-only
    collapsible row under the technician's bubble and nothing else."""

    keywords: str
    filter_used: FilterUsed
    best_sim: float
    rewrite_fallback: bool = False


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


class StepEvent(BaseModel):
    """SSE event carrying one pipeline step's debug meta. UC-04's retrieve
    step is the first to emit one; later steps (UC-05 onward) will add more."""

    type: Literal["step"] = "step"
    step: Literal["retrieve"]
    meta: RetrieveMeta


class MetaEvent(BaseModel):
    """First SSE event of a turn: what the technician said (voice or text),
    plus any model/error-code entities extracted from it (UC-03)."""

    type: Literal["meta"] = "meta"
    transcript: str
    stt_language: str | None = None
    input_mode: Literal["voice", "text"] = "text"
    entities: Entities = Field(default_factory=Entities)


class MetaUpdateEvent(BaseModel):
    """Second meta event of a turn, sent only when the UC-05 web fallback
    actually ran: whether Tavily succeeded, and its failure code if not."""

    type: Literal["meta_update"] = "meta_update"
    web_used: bool
    web_error: str | None = None


class ErrorEvent(BaseModel):
    """SSE event used when a turn cannot continue after streaming has started."""

    type: Literal["error"] = "error"
    code: str
    message: str
    retryable: bool = False


class DoneEvent(BaseModel):
    """Terminal SSE event, sent after any `step` events (UC-04 onward)."""

    type: Literal["done"] = "done"
