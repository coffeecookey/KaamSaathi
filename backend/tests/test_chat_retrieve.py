# UC-04 (retrieve manual chunks): /chat-level behaviour -- the company
# existence check before streaming starts, the `step` event's debug meta,
# and the mid-stream INDEX_UNAVAILABLE error. No network involved.
from app.core import chroma_store
from tests.conftest import read_sse

FORM = {"session_id": "11111111-1111-4111-8111-111111111111", "company": "demo", "history": "[]"}


def test_unknown_company_returns_404_before_streaming(client, tmp_chroma):
    response = client.post("/chat", data={**FORM, "company": "nosuch", "text": "E4 error"})
    assert response.status_code == 404
    assert response.json()["code"] == "UNKNOWN_COMPANY"


def test_e4_question_emits_a_retrieve_step_with_debug_meta(client, tmp_chroma):
    response = client.post("/chat", data={**FORM, "text": "E4 aa raha hai"})
    assert response.status_code == 200
    events = read_sse(response.text)
    step_events = [e for e in events if e["event"] == "step"]
    assert len(step_events) == 1
    meta = step_events[0]["meta"]
    assert meta["keywords"] == "E4 aa raha hai"
    assert meta["filter_used"] == "code"
    assert meta["best_sim"] >= 0.80
    assert meta["rewrite_fallback"] is True
    assert events[-1] == {"event": "done", "type": "done"}


def test_corrupt_index_emits_index_unavailable_error(client, tmp_chroma, monkeypatch):
    class _BrokenCollection:
        def count(self) -> int:
            return 0

        def query(self, **_kwargs):
            raise RuntimeError("corrupt chroma_db")

    monkeypatch.setattr(chroma_store, "get_collection", lambda _company: _BrokenCollection())
    response = client.post("/chat", data={**FORM, "text": "E4 error"})
    assert response.status_code == 200
    events = read_sse(response.text)
    assert events[-1] == {
        "event": "error", "type": "error", "code": "INDEX_UNAVAILABLE",
        "message": "The manual index could not be loaded. Tell your admin.", "retryable": False,
    }
