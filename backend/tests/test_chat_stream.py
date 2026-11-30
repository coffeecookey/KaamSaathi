# UC-08 (stream the step with its source): cross-cutting SSE contract --
# response headers, one turn_id shared by every event, done always last,
# and the heartbeat comment during a slow pipeline call.
import time

from app import config
from tests.conftest import read_sse

FORM = {"session_id": "11111111-1111-4111-8111-111111111111", "company": "demo", "history": "[]"}


def test_response_headers_disable_buffering(client, tmp_chroma):
    response = client.post("/chat", data={**FORM, "text": "E4 aa raha hai"})
    assert response.headers["content-type"].startswith("text/event-stream")
    assert response.headers["cache-control"] == "no-cache"
    assert response.headers["x-accel-buffering"] == "no"
    assert response.headers["connection"] == "keep-alive"


def test_every_event_shares_one_turn_id_and_done_is_last(client, tmp_chroma, fake_draft):
    fake_draft.set_json(
        '{"language": "en", "steps": [{"text": "Clean the filter.", '
        '"quote": "Clean the filter and check the sensor wiring.", "source_id": "M1"}], '
        '"resolved": false, "needs_followup": false, "followup_question": null}'
    )
    response = client.post("/chat", data={**FORM, "text": "E4 aa raha hai"})
    events = read_sse(response.text)

    assert [e["event"] for e in events] == ["meta", "meta_update", "meta_update", "step", "done"]
    assert events[2]["language"] == "en"
    turn_id = events[0]["turn_id"]
    assert turn_id
    assert all(e["turn_id"] == turn_id for e in events)
    assert events[-1]["demo_mode"] is False
    assert isinstance(events[-1]["latency_ms"], int)


def test_two_turns_get_different_turn_ids(client, tmp_chroma):
    first = read_sse(client.post("/chat", data={**FORM, "text": "E4 aa raha hai"}).text)
    second = read_sse(client.post("/chat", data={**FORM, "text": "E4 aa raha hai"}).text)
    assert first[0]["turn_id"] != second[0]["turn_id"]


def test_slow_pipeline_call_still_emits_a_heartbeat(client, tmp_chroma, fake_draft, monkeypatch):
    monkeypatch.setattr(config, "SSE_HEARTBEAT_S", 0.05)

    def slow_draft(*_args, **_kwargs):
        time.sleep(0.2)
        return (
            '{"language": "en", "steps": [], "resolved": false, '
            '"needs_followup": false, "followup_question": null}'
        )

    from app.core import groq_client

    monkeypatch.setattr(groq_client, "draft_completion", slow_draft)
    response = client.post("/chat", data={**FORM, "text": "E4 aa raha hai"})
    assert ": ping" in response.text
