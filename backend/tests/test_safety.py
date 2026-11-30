# UC-07 (safety layer): unit tests on is_safety_topic and apply_safety.
# No network involved; uses the real data/safety_keywords.json.
from app.pipeline import safety
from app.schemas import ManualSource, VerifiedStep, WebSource

MANUAL_STEP = VerifiedStep(
    text="Discharge the capacitor before touching the PCB",
    source=ManualSource(manual_name="demo-manual.pdf", page=3, quote="Discharge the capacitor before touching the PCB"),
    language="en",
)
WEB_REFRIGERANT_STEP = VerifiedStep(
    text="Top up the refrigerant yourself",
    source=WebSource(title="AC forum", url="https://forum.example.com", quote="refrigerant gas can be topped up"),
    language="en",
)
WEB_SAFE_STEP = VerifiedStep(
    text="Clean the indoor filter",
    source=WebSource(title="AC forum", url="https://forum.example.com", quote="Clean the indoor filter every month"),
    language="en",
)


def test_whole_word_match_on_capacitor():
    assert "capacitor" in safety.is_safety_topic("Discharge the capacitor first")


def test_live_demo_matches_but_delivery_does_not():
    assert "live" in safety.is_safety_topic("watch the live demo")
    assert "live" not in safety.is_safety_topic("wait for the delivery")


def test_devanagari_substring_match():
    assert "कैपेसिटर" in safety.is_safety_topic("कैपेसिटर को डिस्चार्ज करें")


def test_manual_step_is_shown_unchanged_but_flagged_in_keywords():
    step, keywords = safety.apply_safety(MANUAL_STEP, "")
    assert step.text == MANUAL_STEP.text
    assert step.safety_restricted is False
    assert "capacitor" in keywords


def test_web_step_on_safety_topic_is_restricted():
    step, keywords = safety.apply_safety(WEB_REFRIGERANT_STEP, "")
    assert step.safety_restricted is True
    assert step.text == "⚠ Web suggestion on a safety topic. Verify with the manual or a supervisor."
    assert step.source.quote is None
    assert "refrigerant" in keywords


def test_web_step_off_topic_is_unchanged():
    step, keywords = safety.apply_safety(WEB_SAFE_STEP, "")
    assert step.safety_restricted is False
    assert step.text == WEB_SAFE_STEP.text
    assert keywords == []


def test_question_alone_can_trigger_a_match_with_no_step():
    step, keywords = safety.apply_safety(None, "gas khatam ho gayi kya?")
    assert step is None
    assert "gas khatam" in keywords


def test_no_match_returns_empty_keywords():
    step, keywords = safety.apply_safety(WEB_SAFE_STEP, "AC is making noise")
    assert keywords == []
    assert step.safety_restricted is False
