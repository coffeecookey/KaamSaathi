# UC-06 (draft and verify a cited step): /chat-level behaviour -- the
# step/followup/refusal events and dropped_steps, with
# groq_client.draft_completion scripted via the fake_draft fixture.
import json

from tests.conftest import read_sse

FORM = {"session_id": "11111111-1111-4111-8111-111111111111", "company": "demo", "history": "[]"}
PARAPHRASE_QUOTE = "clean the air filter monthly"
EXACT_QUOTE = "Clean the filter and check the sensor wiring."


def _draft_json(**overrides) -> str:
    body = {"language": "en", "steps": [], "resolved": False, "needs_followup": False, "followup_question": None}
    body.update(overrides)
    return json.dumps(body)


def test_first_candidate_fails_second_passes_streams_one_step(client, tmp_chroma, fake_draft):
    fake_draft.set_json(_draft_json(steps=[
        {"text": "Clean air filter monthly.", "quote": PARAPHRASE_QUOTE, "source_id": "M1"},
        {"text": "Clean the filter and check sensor wiring.", "quote": EXACT_QUOTE, "source_id": "M1"},
    ]))
    response = client.post("/chat", data={**FORM, "text": "E4 aa raha hai"})
    events = read_sse(response.text)

    steps = [e for e in events if e["event"] == "step"]
    assert len(steps) == 1
    assert steps[0]["source"]["type"] == "manual"
    assert steps[0]["source"]["page"] == 12
    assert not any(e["event"] == "refusal" for e in events)
    assert events[-1]["event"] == "done"
    assert events[-1]["dropped_steps"] == 1
    assert events[-1]["steps_shown"] == 1


def test_all_candidates_fail_emits_refusal_and_no_step(client, tmp_chroma, fake_draft):
    fake_draft.set_json(_draft_json(steps=[
        {"text": "Clean air filter monthly.", "quote": PARAPHRASE_QUOTE, "source_id": "M1"},
        {"text": "Check the gas pressure.", "quote": "check the gas pressure at 150 psi now", "source_id": "M1"},
        {"text": "Replace the PCB.", "quote": "unknown cited source text", "source_id": "M9"},
    ]))
    response = client.post("/chat", data={**FORM, "text": "E4 aa raha hai"})
    events = read_sse(response.text)

    assert not any(e["event"] == "step" for e in events)
    refusals = [e for e in events if e["event"] == "refusal"]
    assert len(refusals) == 1
    assert refusals[0]["reason"] == "all_steps_unverified"
    assert refusals[0]["web_checked"] is False
    assert events[-1]["event"] == "done"
    assert events[-1]["dropped_steps"] == 3
    assert events[-1]["steps_shown"] == 0


def test_resolved_true_emits_resolved_event_and_no_step_or_refusal(client, tmp_chroma, fake_draft):
    fake_draft.set_json(_draft_json(resolved=True))
    response = client.post("/chat", data={**FORM, "text": "E4 ka issue fix ho gaya, thanks"})
    events = read_sse(response.text)

    assert not any(e["event"] in ("step", "refusal", "followup") for e in events)
    resolved = [e for e in events if e["event"] == "resolved"]
    assert len(resolved) == 1
    assert resolved[0]["text"]
    assert events[-1]["event"] == "done"
    assert events[-1]["dropped_steps"] == 0
    assert events[-1]["steps_shown"] == 0


def test_needs_followup_emits_followup_question(client, tmp_chroma, fake_draft):
    fake_draft.set_json(_draft_json(needs_followup=True, followup_question="Which model is it?"))
    response = client.post("/chat", data={**FORM, "text": "E4 but AC is not cooling, not sure which model"})
    events = read_sse(response.text)

    followups = [e for e in events if e["event"] == "followup"]
    assert len(followups) == 1
    assert followups[0]["question"] == "Which model is it?"
    assert events[-1]["event"] == "done"
    assert events[-1]["dropped_steps"] == 0


def test_devanagari_step_keeps_hindi_language_tag(client, tmp_chroma, fake_draft):
    fake_draft.set_json(_draft_json(language="hi", steps=[
        {"text": "फ़िल्टर साफ़ करें और सेंसर जांचें।", "quote": EXACT_QUOTE, "source_id": "M1"},
    ]))
    response = client.post("/chat", data={**FORM, "text": "एसी में ई4 एरर"})
    events = read_sse(response.text)

    steps = [e for e in events if e["event"] == "step"]
    assert len(steps) == 1
    assert steps[0]["language"] == "hi"
    assert steps[0]["text"] == "फ़िल्टर साफ़ करें और सेंसर जांचें।"


def test_empty_steps_without_followup_gives_no_grounded_answer(client, tmp_chroma, fake_draft):
    fake_draft.set_json(_draft_json())
    response = client.post("/chat", data={**FORM, "text": "E4 aa raha hai"})
    events = read_sse(response.text)

    assert not any(e["event"] == "step" for e in events)
    refusals = [e for e in events if e["event"] == "refusal"]
    assert len(refusals) == 1
    assert refusals[0]["reason"] == "no_grounded_answer"
    assert events[-1]["event"] == "done"
    assert events[-1]["dropped_steps"] == 0
    assert events[-1]["steps_shown"] == 0


def test_no_sources_skips_drafting_and_refuses(client, tmp_chroma):
    tmp_chroma("demo", [])
    response = client.post("/chat", data={**FORM, "text": "banana spaceship unrelated topic"})
    events = read_sse(response.text)

    refusals = [e for e in events if e["event"] == "refusal"]
    assert len(refusals) == 1
    assert refusals[0]["reason"] == "no_sources"
    assert events[-1]["event"] == "done"
    assert events[-1]["dropped_steps"] == 0
