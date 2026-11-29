# Typed request/event/response shapes shared between routes and pipeline steps.
# Mirrored (by hand) in frontend/lib/types.ts -- keep the two in sync.
from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field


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


class MetaEvent(BaseModel):
    """First SSE event of a turn: what the technician said (voice or text)."""

    type: Literal["meta"] = "meta"
    transcript: str
    stt_language: str | None = None
    input_mode: Literal["voice", "text"] = "text"


class ErrorEvent(BaseModel):
    """SSE event used when a turn cannot continue after streaming has started."""

    type: Literal["error"] = "error"
    code: str
    message: str
    retryable: bool = False


class DoneEvent(BaseModel):
    """Terminal SSE event. Later use cases (UC-03 onward) will emit `step`
    events between `meta` and `done`; not implemented here."""

    type: Literal["done"] = "done"
