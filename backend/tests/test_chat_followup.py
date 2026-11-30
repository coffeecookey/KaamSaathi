# UC-11 (answer one follow-up question): /chat-level behaviour -- the
# deterministic override that forces a follow-up when both entities and
# retrieval are weak, the "never two in a row" rule, steps winning over a
# follow-up when any verify, and the LLM question length/shape guard.
import json

from app.core.messages import t
from tests.conftest import read_sse

FORM = {"session_id": "11111111-1111-4111-8111-111111111111", "company": "demo", "history": "[]"}
EXACT_QUOTE = "Clean the filter and check the sensor wiring."
FIXED_QUESTION = t("followup.default")


def _draft_json(**overrides) -> str:
    body = {"language": "en", "steps": [], "resolved": False, "needs_followup": False, "followup_question": None}
    body.update(overrides)
    return json.dumps(body)


def _history(*turns: tuple[str, str, str | None]) -> str:
    return json.dumps([{"role": role, "text": text, "outcome": outcome} for role, text, outcome in turns])


def test_deterministic_rule_forces_followup_when_entities_and_sim_are_weak(client, tmp_chroma, fake_draft):
    # No error code/model tag in either text, so similarity lands below
    # WEAK_SIM_THRESHOLD without dropping below MIN_CHUNK_SIM (see conftest's
    # fake_embed_query: three of the chunk's five matching tags are shared).
    tmp_chroma("demo", [{
        "id": "weak-1",
        "text": "filter fan sensor gas cooling problem",
        "metadata": {"manual_name": "demo-manual.pdf", "page": 1, "section": "1.1"},
    }])
    response = client.post("/chat", data={**FORM, "text": "filter fan sensor not working please help"})
    events = read_sse(response.text)

    assert not any(e["event"] in ("step", "refusal") for e in events)
    followups = [e for e in events if e["event"] == "followup"]
    assert len(followups) == 1
    assert followups[0]["question"] == FIXED_QUESTION
    assert events[-1]["event"] == "done"


def test_strong_retrieval_skips_followup_even_without_model(client, tmp_chroma, fake_draft):
    response = client.post("/chat", data={**FORM, "text": "E4 aa raha hai"})
    events = read_sse(response.text)

    assert not any(e["event"] == "followup" for e in events)
    assert events[-1]["event"] == "done"


def test_previous_followup_turn_blocks_a_second_followup_in_a_row(client, tmp_chroma, fake_draft):
    fake_draft.set_json(_draft_json(needs_followup=True, followup_question="Which model again?"))
    history = _history(
        ("technician", "AC kaam nahi kar raha", None),
        ("assistant", FIXED_QUESTION, "followup"),
    )
    response = client.post("/chat", data={**FORM, "history": history, "text": "E4 abhi bhi aa raha hai"})
    events = read_sse(response.text)

    assert not any(e["event"] == "followup" for e in events)
    refusals = [e for e in events if e["event"] == "refusal"]
    assert len(refusals) == 1
    assert refusals[0]["reason"] == "no_grounded_answer"


def test_followup_answer_with_error_code_streams_a_step(client, tmp_chroma, fake_draft):
    fake_draft.set_json(_draft_json(steps=[
        {"text": "Clean the filter and check the sensor wiring.", "quote": EXACT_QUOTE, "source_id": "M1"},
    ]))
    history = _history(
        ("technician", "AC kaam nahi kar raha", None),
        ("assistant", FIXED_QUESTION, "followup"),
    )
    response = client.post("/chat", data={**FORM, "history": history, "text": "E4"})
    events = read_sse(response.text)

    assert events[0]["entities"]["error_code"] == "E4"
    steps = [e for e in events if e["event"] == "step"]
    assert len(steps) == 1
    assert not any(e["event"] in ("followup", "refusal") for e in events)


def test_llm_followup_and_steps_step_wins_when_verified(client, tmp_chroma, fake_draft):
    fake_draft.set_json(_draft_json(
        needs_followup=True, followup_question="Which model is it?",
        steps=[{"text": "Clean the filter and check the sensor wiring.", "quote": EXACT_QUOTE, "source_id": "M1"}],
    ))
    response = client.post("/chat", data={**FORM, "text": "E4 aa raha hai"})
    events = read_sse(response.text)

    assert not any(e["event"] == "followup" for e in events)
    steps = [e for e in events if e["event"] == "step"]
    assert len(steps) == 1


def test_llm_followup_question_over_150_chars_falls_back_to_fixed_text(client, tmp_chroma, fake_draft):
    long_question = "Could you please tell me " + "a" * 140 + "?"
    assert len(long_question) > 150
    fake_draft.set_json(_draft_json(needs_followup=True, followup_question=long_question))
    response = client.post("/chat", data={**FORM, "text": "E4 but AC is not cooling, not sure which model"})
    events = read_sse(response.text)

    followups = [e for e in events if e["event"] == "followup"]
    assert len(followups) == 1
    assert followups[0]["question"] == FIXED_QUESTION


def test_llm_two_question_followup_falls_back_to_fixed_text(client, tmp_chroma, fake_draft):
    fake_draft.set_json(_draft_json(needs_followup=True, followup_question="What error code? What model is it?"))
    response = client.post("/chat", data={**FORM, "text": "E4 but AC is not cooling, not sure which model"})
    events = read_sse(response.text)

    followups = [e for e in events if e["event"] == "followup"]
    assert len(followups) == 1
    assert followups[0]["question"] == FIXED_QUESTION
