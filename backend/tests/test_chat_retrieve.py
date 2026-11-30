# UC-04 (retrieve manual chunks): /chat-level behaviour -- the company
# existence check before streaming starts, the retrieval `meta_update`, and
# the mid-stream INDEX_UNAVAILABLE error. No network involved.
from app.core import chroma_store
from tests.conftest import read_sse

FORM = {"session_id": "11111111-1111-4111-8111-111111111111", "company": "demo", "history": "[]"}


def test_unknown_company_returns_404_before_streaming(client, tmp_chroma):
    response = client.post("/chat", data={**FORM, "company": "nosuch", "text": "E4 error"})
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "UNKNOWN_COMPANY"


def test_e4_question_emits_a_retrieve_meta_update(client, tmp_chroma):
    response = client.post("/chat", data={**FORM, "text": "E4 aa raha hai"})
    assert response.status_code == 200
    events = read_sse(response.text)
    meta_updates = [e for e in events if e["event"] == "meta_update"]
    assert len(meta_updates) == 2  # retrieval, then UC-09's post-draft language
    meta = meta_updates[0]
    assert meta["keywords"] == "E4 aa raha hai"
    assert meta["filter_used"] == "code"
    assert meta["best_sim"] >= 0.80
    assert meta["rewrite_fallback"] is True

    turn_id = events[0]["turn_id"]
    assert all(e["turn_id"] == turn_id for e in events)
    assert events[-1]["event"] == "done"
    assert events[-1]["dropped_steps"] == 0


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
    assert events[-1]["event"] == "error"
    assert events[-1]["code"] == "INDEX_UNAVAILABLE"
    assert events[-1]["message"] == "The manual index could not be loaded. Tell your admin."
    assert events[-1]["retryable"] is False
