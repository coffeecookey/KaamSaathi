# Unit tests for the Groq wrapper's retry-on-429 and failure-mapping logic.
# Mocks groq_client._call_whisper directly; never touches the network.
import httpx
import pytest
from groq import APITimeoutError, RateLimitError

from app.core import groq_client
from app.core.errors import AppError

# Captured before the autouse fake_draft fixture (conftest.py) replaces
# groq_client.draft_completion for every test; these two tests restore it to
# exercise the real retry/error-mapping logic instead of the fake.
_REAL_DRAFT_COMPLETION = groq_client.draft_completion


def _rate_limit_error() -> RateLimitError:
    response = httpx.Response(429, request=httpx.Request("POST", "https://groq"))
    return RateLimitError("rate limited", response=response, body=None)


def test_second_429_raises_rate_limited(monkeypatch):
    monkeypatch.setattr(groq_client.time, "sleep", lambda _s: None)
    monkeypatch.setattr(groq_client, "_call_whisper", lambda *_a: (_ for _ in ()).throw(_rate_limit_error()))

    with pytest.raises(AppError) as exc_info:
        groq_client.transcribe_audio(b"bytes", "audio.webm")
    assert exc_info.value.code == "RATE_LIMITED"


def test_first_429_then_success_returns_transcript(monkeypatch):
    monkeypatch.setattr(groq_client.time, "sleep", lambda _s: None)
    calls = {"n": 0}

    def flaky(*_args):
        calls["n"] += 1
        if calls["n"] == 1:
            raise _rate_limit_error()
        return {"text": "E4 error", "language": "hi", "segments": []}

    monkeypatch.setattr(groq_client, "_call_whisper", flaky)
    result = groq_client.transcribe_audio(b"bytes", "audio.webm")
    assert result.text == "E4 error"


def test_timeout_raises_stt_failed(monkeypatch):
    def timeout(*_args):
        raise APITimeoutError(request=httpx.Request("POST", "https://groq"))

    monkeypatch.setattr(groq_client, "_call_whisper", timeout)
    with pytest.raises(AppError) as exc_info:
        groq_client.transcribe_audio(b"bytes", "audio.webm")
    assert exc_info.value.code == "STT_FAILED"


def test_draft_second_429_raises_rate_limited(monkeypatch):
    monkeypatch.setattr(groq_client, "draft_completion", _REAL_DRAFT_COMPLETION)
    monkeypatch.setattr(groq_client.time, "sleep", lambda _s: None)
    monkeypatch.setattr(groq_client, "_call_draft", lambda *_a: (_ for _ in ()).throw(_rate_limit_error()))

    with pytest.raises(AppError) as exc_info:
        groq_client.draft_completion("system", "user")
    assert exc_info.value.code == "RATE_LIMITED"


def test_draft_timeout_raises_llm_failed(monkeypatch):
    monkeypatch.setattr(groq_client, "draft_completion", _REAL_DRAFT_COMPLETION)

    def timeout(*_args):
        raise APITimeoutError(request=httpx.Request("POST", "https://groq"))

    monkeypatch.setattr(groq_client, "_call_draft", timeout)
    with pytest.raises(AppError) as exc_info:
        groq_client.draft_completion("system", "user")
    assert exc_info.value.code == "LLM_FAILED"
