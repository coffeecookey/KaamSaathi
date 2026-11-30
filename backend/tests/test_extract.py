# UC-03 (extract model number and error code): pure unit tests on
# extract_entities, no HTTP/client/network involved.
from app.pipeline.extract import extract_entities
from app.schemas import HistoryTurn

VARIANTS = ["E 4 aa raha hai", "e-4", "E four", "ई 4", "E04", "error code e4"]


def test_e_variants_all_give_e4():
    for text in VARIANTS:
        entities = extract_entities(text, [], [])
        assert entities.error_code == "E4", text


def test_ch_05_blink_gives_ch5():
    entities = extract_entities("CH 05 blink kar raha", [], [])
    assert entities.error_code == "CH5"


def test_voltage_and_tonnage_give_no_model_or_code():
    entities = extract_entities("230V supply hai, 1.5 ton AC", [], [])
    assert entities.model is None
    assert entities.error_code is None


def test_known_model_typo_is_fuzzy_matched_to_its_canonical_spelling():
    # STT/typing mangles one character; rapidfuzz.fuzz.ratio("AR18-TY3QBUB"
    # stripped, "AR18TY3QBUA") is ~91, over the config.MODEL_FUZZY_MATCH_RATIO cutoff.
    entities = extract_entities("model AR18-TY3QBUB E1", [], ["AR18TY3QBUA"])
    assert entities.model == "AR18TY3QBUA"
    assert entities.model_known is True
    assert entities.where == {"$and": [{"ec_E1": True}, {"m_AR18TY3QBUA": True}]}


def test_unmatched_model_is_not_known_and_excluded_from_filter():
    entities = extract_entities("model AR18-TY3QBUB E1", [], [])
    assert entities.model_known is False
    assert entities.where == {"ec_E1": True}


def test_history_carries_forward_a_missing_code():
    history = [HistoryTurn(role="technician", text="E4 error aa raha hai")]
    entities = extract_entities("abhi bhi aa raha hai", history, [])
    assert entities.error_code == "E4"
    assert entities.source == "history"


def test_pcb_is_not_mistaken_for_a_code():
    entities = extract_entities("PCB 2 baar check kiya", [], [])
    assert entities.error_code is None


def test_h2o_is_not_mistaken_for_a_code():
    entities = extract_entities("H2O leak dikh raha hai", [], [])
    assert entities.error_code is None


def test_two_codes_last_one_wins_without_a_trigger_word():
    entities = extract_entities("pehle E1 tha ab E4", [], [])
    assert entities.error_code == "E4"
    assert entities.all_codes == ["E1", "E4"]


def test_trigger_word_wins_even_when_not_the_last_code():
    entities = extract_entities("error E1, normal E4", [], [])
    assert entities.error_code == "E1"
    assert entities.all_codes == ["E1", "E4"]


def test_bare_number_without_a_code_letter_is_not_extracted():
    entities = extract_entities("error 4 aa raha hai", [], [])
    assert entities.error_code is None


def test_plain_for_elsewhere_is_untouched():
    entities = extract_entities("wait for it to cool down", [], [])
    assert entities.error_code is None


def test_extract_entities_never_raises(monkeypatch):
    import app.pipeline.extract as extract_module

    def _boom(*_args, **_kwargs):
        raise RuntimeError("boom")

    monkeypatch.setattr(extract_module, "_extract_from_text", _boom)
    entities = extract_entities("E4 error", [], [])
    assert entities.source == "none"
