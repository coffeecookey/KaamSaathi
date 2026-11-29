# Shared test fixtures: a FastAPI test client, a fake Groq transcription
# backend, and an SSE line reader. No test here touches the network.
import json

import pytest
from fastapi.testclient import TestClient

from app import config
from app.core import groq_client
from app.main import app


@pytest.fixture(autouse=True)
def not_demo_mode(monkeypatch):
    """Tests run with no GROQ_API_KEY, which would otherwise force
    DEMO_MODE on; default it off so voice tests exercise the real path."""
    monkeypatch.setattr(config, "DEMO_MODE", False)


class FakeGroq:
    """Swaps in for core.groq_client.transcribe_audio. Call `.set(...)` to
    script the next response, or `.fail_with(...)` to script an AppError."""

    def __init__(self):
        self._result = groq_client.GroqTranscription(text="AC mein E4 error aa raha hai", language="hi", avg_no_speech_prob=0.1)
        self._error = None

    def set(self, text: str, language: str | None = "hi", avg_no_speech_prob: float | None = 0.1):
        self._result = groq_client.GroqTranscription(text=text, language=language, avg_no_speech_prob=avg_no_speech_prob)
        self._error = None

    def fail_with(self, error: Exception):
        self._error = error

    def __call__(self, audio_bytes: bytes, filename: str) -> groq_client.GroqTranscription:
        if self._error is not None:
            raise self._error
        return self._result


@pytest.fixture
def fake_groq(monkeypatch):
    fake = FakeGroq()
    monkeypatch.setattr(groq_client, "transcribe_audio", fake)
    yield fake


@pytest.fixture
def client():
    return TestClient(app)


def read_sse(response_text: str) -> list[dict]:
    """Parse an SSE response body into a list of {"event":..., **data}."""
    events = []
    for block in response_text.strip().split("\n\n"):
        if not block.strip():
            continue
        event_name, data_line = block.split("\n", 1)
        data = json.loads(data_line.removeprefix("data: "))
        events.append({"event": event_name.removeprefix("event: "), **data})
    return events
