# UC-10 (report the result and get the next step): /chat-level behaviour
# for the `history` form field -- it reaches the draft prompt, invalid or
# oversized history never fails the turn, and a resolved report short-
# circuits to a `resolved` event with no step.
import json

from tests.conftest import read_sse

FORM = {"session_id": "11111111-1111-4111-8111-111111111111", "company": "demo", "history": "[]"}


def _history(*turns: tuple[str, str]) -> str:
    return json.dumps([{"role": role, "text": text} for role, text in turns])


def test_prior_step_reaches_the_draft_prompt(client, tmp_chroma, fake_draft):
    history = _history(
        ("technician", "E4 aa raha hai"),
        ("assistant", "Clean the air filter."),
    )
    client.post("/chat", data={**FORM, "history": history, "text": "filter saaf kar diya, abhi bhi E4"})
    assert "Clean the air filter." in fake_draft.calls[-1]
    assert "filter saaf kar diya, abhi bhi E4" in fake_draft.calls[-1]


def test_malformed_history_json_still_works_as_a_fresh_question(client, tmp_chroma):
    response = client.post("/chat", data={**FORM, "history": "not valid json", "text": "E4 aa raha hai"})
    assert response.status_code == 200
    events = read_sse(response.text)
    assert events[0]["event"] == "meta"
    assert not any(e["event"] == "error" for e in events)


def test_history_with_a_bad_turn_shape_still_works(client, tmp_chroma):
    bad_history = json.dumps([{"role": "nobody", "text": "x"}])
    response = client.post("/chat", data={**FORM, "history": bad_history, "text": "E4 aa raha hai"})
    assert response.status_code == 200
    events = read_sse(response.text)
    assert events[0]["event"] == "meta"


def test_oversized_history_is_dropped_without_failing_the_turn(client, tmp_chroma, fake_draft):
    history = _history(*[("technician", "a" * 500) for _ in range(10)])
    response = client.post("/chat", data={**FORM, "history": history, "text": "E4 aa raha hai"})
    assert response.status_code == 200
    assert "Recent turns" not in fake_draft.calls[-1]


def test_new_error_code_overrides_the_one_in_history(client, tmp_chroma):
    history = _history(("technician", "E4 aa raha hai"), ("assistant", "Clean the air filter."))
    response = client.post("/chat", data={**FORM, "history": history, "text": "ab E1 aa raha hai"})
    events = read_sse(response.text)
    assert events[0]["entities"]["error_code"] == "E1"
    assert events[0]["entities"]["source"] == "turn"


def test_resolved_report_with_history_emits_resolved_and_no_step(client, tmp_chroma, fake_draft):
    fake_draft.set_json(
        '{"language": "en", "steps": [], "resolved": true, "needs_followup": false, "followup_question": null}'
    )
    history = _history(("technician", "E4 aa raha hai"), ("assistant", "Clean the air filter."))
    response = client.post("/chat", data={**FORM, "history": history, "text": "ho gaya, thanks"})
    events = read_sse(response.text)

    assert not any(e["event"] in ("step", "refusal", "followup") for e in events)
    resolved = [e for e in events if e["event"] == "resolved"]
    assert len(resolved) == 1
    assert events[-1]["event"] == "done"
