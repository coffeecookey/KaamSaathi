# UC-16 (DEMO_MODE without GROQ_API_KEY): /chat-level replay behaviour --
# cache hits/misses, the 0b.10 match guards, the `after` link between
# turns, and voice being unavailable. No network, no real cache file.
from app import config
from app.core import demo_mode
from tests.conftest import read_sse

FORM = {"session_id": "11111111-1111-4111-8111-111111111111", "company": "demo", "history": "[]"}

_STEP_ONE = {
    "type": "step", "index": 0, "text": "Check the indoor coil sensor connection.", "language": "hi-Latn",
    "safety_restricted": False,
    "source": {"type": "manual", "manual_id": "abc", "manual_name": "Demo Manual", "page": 2, "section": "Troubleshooting", "chunk_id": "abc:2:0", "quote": "Check the connection of the indoor coil temperature sensor", "similarity": 0.9},
}
_STEP_TWO = {**_STEP_ONE, "text": "Replace the sensor if resistance is out of range."}


def _entry(entry_id: str, after: str | None, code: str, phrases: list[str], step: dict) -> dict:
    return {
        "id": entry_id, "after": after, "code": code, "match_phrases": phrases, "expected_outcome": "step",
        "events": [
            {"event": "meta", "data": {"session_id": "recorded", "demo_mode": False, "input_mode": "text", "transcript": phrases[0], "entities": {"model": None, "model_known": False, "error_code": code, "source": "turn", "all_codes": [code]}, "web_enabled": False}},
            {"event": "step", "data": step},
            {"event": "done", "data": {"demo_mode": False, "steps_shown": 1, "dropped_steps": 0, "latency_ms": 1200}},
        ],
    }


def _load_fake_cache() -> None:
    cache = {
        "version": 1, "generated_at": "2026-01-01T00:00:00Z", "index_built_at": None, "company": "demo",
        "entries": [
            _entry("q1_e4", None, "E4", ["mera split ac e4 error dikha raha hai", "ac me e4 aa raha hai"], _STEP_ONE),
            _entry("q1_e4_t2", "q1_e4", "E4", ["sensor check kar liya abhi bhi e4 aa raha hai"], _STEP_TWO),
        ],
    }
    from app.schemas import DemoCache

    demo_mode._cache = DemoCache.model_validate(cache)


def test_chip_text_replays_a_cited_step_with_demo_mode_true(client, monkeypatch):
    monkeypatch.setattr(config, "DEMO_MODE", True)
    _load_fake_cache()
    response = client.post("/chat", data={**FORM, "text": "mera split ac e4 error dikha raha hai"})
    events = read_sse(response.text)
    assert events[0]["event"] == "meta"
    assert events[0]["demo_mode"] is True
    assert events[0]["demo_entry_id"] == "q1_e4"
    steps = [e for e in events if e["event"] == "step"]
    assert steps[0]["text"] == _STEP_ONE["text"]
    assert events[-1]["event"] == "done"
    assert events[-1]["demo_mode"] is True


def test_turn_two_phrase_after_turn_one_gives_the_turn_two_entry(client, monkeypatch):
    monkeypatch.setattr(config, "DEMO_MODE", True)
    _load_fake_cache()
    history = '[{"role": "technician", "text": "mera split ac e4 error dikha raha hai", "demo_entry_id": "q1_e4"}]'
    response = client.post("/chat", data={**FORM, "history": history, "text": "sensor check kar liya abhi bhi e4 aa raha hai"})
    events = read_sse(response.text)
    assert events[0]["demo_entry_id"] == "q1_e4_t2"
    steps = [e for e in events if e["event"] == "step"]
    assert steps[0]["text"] == _STEP_TWO["text"]


def test_bare_code_word_alone_does_not_replay_any_entry(client, monkeypatch):
    monkeypatch.setattr(config, "DEMO_MODE", True)
    _load_fake_cache()
    response = client.post("/chat", data={**FORM, "text": "ac"})
    events = read_sse(response.text)
    assert [e["event"] for e in events] == ["meta", "refusal", "done"]
    assert events[1]["reason"] == "demo_not_cached"


def test_different_error_code_does_not_replay_the_e4_entry(client, monkeypatch):
    monkeypatch.setattr(config, "DEMO_MODE", True)
    _load_fake_cache()
    response = client.post("/chat", data={**FORM, "text": "ac mein e1 aa raha hai abhi bhi"})
    events = read_sse(response.text)
    assert events[1]["event"] == "refusal"
    assert events[1]["reason"] == "demo_not_cached"


def test_unknown_text_gives_demo_not_cached_refusal(client, monkeypatch):
    monkeypatch.setattr(config, "DEMO_MODE", True)
    _load_fake_cache()
    response = client.post("/chat", data={**FORM, "text": "washing machine kaise theek karein"})
    events = read_sse(response.text)
    assert [e["event"] for e in events] == ["meta", "refusal", "done"]
    assert events[1]["reason"] == "demo_not_cached"
    assert not any(e["event"] == "step" for e in events)


def test_voice_is_unavailable_in_demo_mode(client, monkeypatch):
    monkeypatch.setattr(config, "DEMO_MODE", True)
    _load_fake_cache()
    files = {"audio": ("clip.webm", b"bytes", "audio/webm")}
    response = client.post("/chat", data=FORM, files=files)
    events = read_sse(response.text)
    assert events[0]["event"] == "meta"
    assert events[0]["demo_mode"] is True
    assert events[1]["event"] == "error"
    assert events[1]["code"] == "STT_UNAVAILABLE"


def test_missing_cache_file_logs_warning_and_every_turn_misses(client, monkeypatch):
    monkeypatch.setattr(config, "DEMO_MODE", True)
    monkeypatch.setattr(config, "DEMO_CACHE_PATH", "/nonexistent/demo_cache.json")
    demo_mode.load_cache()
    response = client.post("/chat", data={**FORM, "text": "mera split ac e4 error dikha raha hai"})
    events = read_sse(response.text)
    assert events[1]["reason"] == "demo_not_cached"
