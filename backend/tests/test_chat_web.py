# UC-05 (web search fallback): /chat-level behaviour -- the meta_update
# event appears only when retrieval is weak, WEB_ENABLED and not demo mode.
# No network involved; the fake_tavily fixture stands in for Tavily.
from app import config
from tests.conftest import read_sse

FORM = {"session_id": "11111111-1111-4111-8111-111111111111", "company": "demo", "history": "[]"}
WEAK_TEXT = "banana spaceship unrelated topic"


def test_weak_retrieval_with_web_enabled_emits_meta_update(client, tmp_chroma, fake_tavily):
    fake_tavily.set([{"title": "AC E4 fix", "url": "https://forum.example.com/e4", "content": "x" * 100}])
    response = client.post("/chat", data={**FORM, "text": WEAK_TEXT})
    events = read_sse(response.text)
    meta_updates = [e for e in events if e["event"] == "meta_update"]
    assert len(meta_updates) == 3  # retrieval, web, then UC-09's post-draft language
    assert meta_updates[1]["web_used"] is True
    assert meta_updates[1]["web_error"] is None
    assert events[-1]["event"] == "done"
    assert events[-1]["dropped_steps"] == 0


def test_strong_retrieval_never_calls_tavily(client, tmp_chroma, fake_tavily):
    response = client.post("/chat", data={**FORM, "text": "E4 aa raha hai"})
    events = read_sse(response.text)
    meta_updates = [e for e in events if e["event"] == "meta_update"]
    assert len(meta_updates) == 2  # retrieval, then UC-09's post-draft language; the web stage never ran
    assert meta_updates[0]["web_used"] is None
    assert fake_tavily.calls == []


def test_web_disabled_skips_search_even_when_weak(client, tmp_chroma, monkeypatch):
    monkeypatch.setattr(config, "WEB_ENABLED", False)
    response = client.post("/chat", data={**FORM, "text": WEAK_TEXT})
    events = read_sse(response.text)
    meta_updates = [e for e in events if e["event"] == "meta_update"]
    assert len(meta_updates) == 1  # retrieval only; zero chunks means no draft call either
    assert meta_updates[0]["web_used"] is None


def test_demo_mode_skips_search_even_when_weak_and_enabled(client, tmp_chroma, fake_tavily, monkeypatch):
    """UC-16: demo mode replays the cache instead of running the live
    pipeline at all, so retrieval/web never run regardless of weakness."""
    monkeypatch.setattr(config, "DEMO_MODE", True)
    response = client.post("/chat", data={**FORM, "text": WEAK_TEXT})
    events = read_sse(response.text)
    assert not any(e["event"] == "meta_update" for e in events)
    assert fake_tavily.calls == []


def test_tavily_failure_still_emits_meta_update_with_error(client, tmp_chroma, fake_tavily):
    fake_tavily.fail_with(TimeoutError("boom"))
    response = client.post("/chat", data={**FORM, "text": WEAK_TEXT})
    events = read_sse(response.text)
    meta_updates = [e for e in events if e["event"] == "meta_update"]
    assert len(meta_updates) == 2  # retrieval, web-error; zero sources means no draft call either
    assert meta_updates[1]["web_used"] is False
    assert meta_updates[1]["web_error"] == "TimeoutError"
    assert events[-1]["event"] == "done"
    assert events[-1]["dropped_steps"] == 0
