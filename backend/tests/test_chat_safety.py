# UC-07 (safety layer): /chat-level behaviour -- the `warning` event
# ordering, web-step restriction, and the question-only banner. fake_draft
# scripts the draft LLM; no network involved.
import json

from tests.conftest import read_sse

FORM = {"session_id": "11111111-1111-4111-8111-111111111111", "company": "demo", "history": "[]"}
MANUAL_QUOTE = "Clean the filter and check the sensor wiring."


def _draft_json(**overrides) -> str:
    body = {"language": "en", "steps": [], "resolved": False, "needs_followup": False, "followup_question": None}
    body.update(overrides)
    return json.dumps(body)


def test_manual_safety_step_gets_banner_before_step_unchanged(client, tmp_chroma, fake_draft):
    fake_draft.set_json(_draft_json(steps=[
        {"text": "Discharge the capacitor before touching the PCB.", "quote": MANUAL_QUOTE, "source_id": "M1"},
    ]))
    response = client.post("/chat", data={**FORM, "text": "E4 aa raha hai"})
    events = read_sse(response.text)

    types = [e["event"] for e in events]
    assert types.index("warning") < types.index("step")
    step = next(e for e in events if e["event"] == "step")
    assert step["text"] == "Discharge the capacitor before touching the PCB."
    assert step["safety_restricted"] is False


def test_web_step_on_safety_topic_is_restricted_and_banner_shown(client, tmp_chroma, fake_tavily, fake_draft):
    fake_tavily.set([{"title": "AC forum", "url": "https://forum.example.com/e4", "content": "refrigerant gas info " + "x" * 100}])
    fake_draft.set_json(_draft_json(steps=[
        {"text": "Top up the refrigerant gas yourself.", "quote": "refrigerant gas info " + "x" * 20, "source_id": "W1"},
    ]))
    response = client.post("/chat", data={**FORM, "text": "banana spaceship unrelated topic"})
    events = read_sse(response.text)

    assert any(e["event"] == "warning" for e in events)
    step = next(e for e in events if e["event"] == "step")
    assert step["safety_restricted"] is True
    assert step["text"] == "⚠ Web suggestion on a safety topic. Verify with the manual or a supervisor."
    assert step["source"]["quote"] is None
    assert step["source"]["url"] == "https://forum.example.com/e4"


def test_web_step_off_topic_gets_no_banner(client, tmp_chroma, fake_tavily, fake_draft):
    fake_tavily.set([{"title": "AC forum", "url": "https://forum.example.com/e4", "content": "Clean the indoor filter " + "x" * 100}])
    fake_draft.set_json(_draft_json(steps=[
        {"text": "Clean the indoor filter.", "quote": "Clean the indoor filter " + "x" * 20, "source_id": "W1"},
    ]))
    response = client.post("/chat", data={**FORM, "text": "banana spaceship unrelated topic"})
    events = read_sse(response.text)

    assert not any(e["event"] == "warning" for e in events)
    step = next(e for e in events if e["event"] == "step")
    assert step["safety_restricted"] is False
    assert step["text"] == "Clean the indoor filter."


def test_question_match_shows_banner_over_non_safety_manual_step(client, tmp_chroma, fake_draft):
    fake_draft.set_json(_draft_json(steps=[
        {"text": "Clean the filter and check sensor wiring.", "quote": MANUAL_QUOTE, "source_id": "M1"},
    ]))
    response = client.post("/chat", data={**FORM, "text": "E4 gas khatam ho gayi kya?"})
    events = read_sse(response.text)

    types = [e["event"] for e in events]
    assert types.index("warning") < types.index("step")
    step = next(e for e in events if e["event"] == "step")
    assert step["text"] == "Clean the filter and check sensor wiring."


def test_exactly_one_warning_event_when_both_question_and_step_match(client, tmp_chroma, fake_draft):
    fake_draft.set_json(_draft_json(steps=[
        {"text": "Discharge the capacitor before touching the PCB.", "quote": MANUAL_QUOTE, "source_id": "M1"},
    ]))
    response = client.post("/chat", data={**FORM, "text": "E4 karant lag raha hai"})
    events = read_sse(response.text)
    assert len([e for e in events if e["event"] == "warning"]) == 1
