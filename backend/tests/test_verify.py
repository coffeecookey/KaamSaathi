# UC-06 (verify a cited step): unit tests on verify_step and its
# normalisation helper. No network involved.
from app.pipeline.verify import VerifyFailure, verify_step
from app.schemas import DraftCandidate, LabeledSource

MANUAL_SOURCE = LabeledSource(
    id="M1", type="manual", text="E4 means the indoor fan sensor has failed. Clean the filter and check the sensor wiring.",
    manual_name="demo-manual.pdf", page=12, section="4.2", chunk_id="demo-e4-1",
)


def test_exact_quote_passes_with_manual_source_meta():
    candidate = DraftCandidate(text="Clean the air filter.", quote="Clean the filter and check the sensor wiring.", source_id="M1")
    result = verify_step(candidate, [MANUAL_SOURCE], "en")
    assert not isinstance(result, VerifyFailure)
    assert result.source.type == "manual"
    assert result.source.page == 12
    assert result.source.quote


def test_case_whitespace_and_curly_quote_differences_still_pass():
    source = LabeledSource(id="M1", type="manual", text="Check the “gas pressure” valve   before restarting the unit.")
    candidate = DraftCandidate(text="Check the gas valve.", quote='CHECK THE "GAS PRESSURE" VALVE BEFORE', source_id="M1")
    result = verify_step(candidate, [source], "en")
    assert not isinstance(result, VerifyFailure)


def test_line_break_hyphenation_is_rejoined_before_matching():
    source = LabeledSource(id="M1", type="manual", text="Replace the compres-\nsor capacitor if it reads open circuit.")
    candidate = DraftCandidate(text="Replace the capacitor.", quote="Replace the compressor capacitor if it reads", source_id="M1")
    result = verify_step(candidate, [source], "en")
    assert not isinstance(result, VerifyFailure)


def test_paraphrased_quote_fails_with_quote_mismatch():
    candidate = DraftCandidate(text="Clean the filter monthly.", quote="clean the air filter monthly", source_id="M1")
    result = verify_step(candidate, [MANUAL_SOURCE], "en")
    assert isinstance(result, VerifyFailure)
    assert result.reason == "quote_mismatch"


def test_unknown_source_id_fails_unknown_source():
    candidate = DraftCandidate(text="Check the gas pressure.", quote="Clean the filter and check the sensor wiring.", source_id="M4")
    result = verify_step(candidate, [MANUAL_SOURCE], "en")
    assert isinstance(result, VerifyFailure)
    assert result.reason == "unknown_source"


def test_short_quote_fails_quote_length():
    candidate = DraftCandidate(text="Clean it.", quote="Clean the filter.", source_id="M1")
    result = verify_step(candidate, [MANUAL_SOURCE], "en")
    assert isinstance(result, VerifyFailure)
    assert result.reason == "quote_length"
