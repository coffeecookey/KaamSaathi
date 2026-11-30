# UC-06 (draft candidate steps): unit tests on build_sources and
# draft_steps, with groq_client.draft_completion monkeypatched. No network.
import pytest

from app.core import groq_client
from app.core.errors import AppError
from app.pipeline.draft import build_sources, draft_steps
from app.schemas import Chunk, WebResult

CHUNK = Chunk(id="demo-e4-1", text="Clean the filter and check the sensor wiring.", manual_name="demo-manual.pdf", page=12, section="4.2", similarity=0.9)
WEB = WebResult(id="W1", title="AC E4 fix", url="https://forum.example.com/e4", domain="forum.example.com", content="x" * 100)
VALID_JSON = '{"language": "en", "steps": [{"text": "Clean the filter.", "quote": "Clean the filter and check the sensor wiring.", "source_id": "M1"}], "resolved": false, "needs_followup": false, "followup_question": null}'


def test_build_sources_labels_chunks_m_and_web_w():
    sources = build_sources([CHUNK], [WEB])
    assert [s.id for s in sources] == ["M1", "W1"]
    assert sources[0].type == "manual" and sources[0].chunk_id == "demo-e4-1"
    assert sources[1].type == "web" and sources[1].domain == "forum.example.com"


def test_draft_steps_parses_valid_json(monkeypatch):
    monkeypatch.setattr(groq_client, "draft_completion", lambda *_a, **_k: VALID_JSON)
    result = draft_steps("E4 error", [], build_sources([CHUNK], []))
    assert result.steps[0].source_id == "M1"
    assert result.language == "en"


def test_invalid_json_retries_once_then_succeeds(monkeypatch):
    calls = {"n": 0}

    def flaky(_system, _user):
        calls["n"] += 1
        return "not json" if calls["n"] == 1 else VALID_JSON

    monkeypatch.setattr(groq_client, "draft_completion", flaky)
    result = draft_steps("E4 error", [], build_sources([CHUNK], []))
    assert calls["n"] == 2
    assert result.steps[0].source_id == "M1"


def test_invalid_json_twice_raises_llm_failed(monkeypatch):
    monkeypatch.setattr(groq_client, "draft_completion", lambda *_a, **_k: "not json")
    with pytest.raises(AppError) as exc_info:
        draft_steps("E4 error", [], build_sources([CHUNK], []))
    assert exc_info.value.code == "LLM_FAILED"
