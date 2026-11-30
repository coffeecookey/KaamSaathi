# UC-04 (retrieve manual chunks): unit tests on retrieve_chunks against a
# throwaway Chroma collection (tmp_chroma fixture) with the fake e5 embedder.
# Rewrite always falls back to the raw text here (fake_rewrite fixture), so
# these tests exercise the filter/fallback/weak logic in isolation.
from app import config
from app.core import chroma_store
from app.pipeline.retrieve import retrieve_chunks
from app.schemas import Entities


def test_e4_question_matches_seeded_chunk_strongly(tmp_chroma):
    entities = Entities(error_code="E4", source="turn", where={"ec_E4": True})
    result = retrieve_chunks("E4 aa raha hai", [], entities, "demo")
    assert result.filter_used == "code"
    assert result.best_sim >= config.WEAK_SIM_THRESHOLD
    assert result.weak is False
    assert result.chunks[0].id == "demo-e4-1"


def test_unmatched_error_code_falls_back_to_unfiltered(tmp_chroma):
    entities = Entities(error_code="E99", source="turn", where={"ec_E99": True})
    result = retrieve_chunks("E99 aa raha hai", [], entities, "demo")
    assert result.filter_used == "unfiltered_fallback"


def test_unrelated_question_drops_every_chunk_as_weak(tmp_chroma):
    result = retrieve_chunks("banana spaceship unrelated topic", [], Entities(), "demo")
    assert result.chunks == []
    assert result.weak is True


def test_empty_collection_is_weak_with_zero_chunks(tmp_chroma):
    tmp_chroma("empty_co", [])
    result = retrieve_chunks("E4 aa raha hai", [], Entities(), "empty_co")
    assert result.chunks == []
    assert result.weak is True
    assert result.collection_count == 0


def test_rewrite_fallback_flag_is_surfaced(tmp_chroma):
    result = retrieve_chunks("E4 aa raha hai", [], Entities(), "demo")
    assert result.rewrite_fallback is True  # fake_rewrite fixture always falls back


def test_weak_model_filter_mitigates_to_the_stronger_code_only_result(tmp_chroma):
    """A model filter can exclude the right manual. If the filtered best
    similarity is weak, UC-04 re-runs code-only and keeps whichever set
    scores higher (edge case)."""
    collection = chroma_store._client().get_collection(f"{config.CHROMA_COLLECTION_PREFIX}demo")
    collection.add(
        ids=["wrong-model", "code-only"],
        embeddings=[
            [0, 0.75, 0, 0.6614378, 0, 0, 0, 0],  # 0.75 similarity to an "E4"-only query
            [0, 1, 0, 0, 0, 0, 0, 0],  # 1.0 similarity to an "E4"-only query
        ],
        documents=["Wrong model E4 note", "Generic E4 note"],
        metadatas=[{"ec_E4": True, "m_BADMODEL": True}, {"ec_E4": True}],
    )
    entities = Entities(
        error_code="E4", model="BADMODEL", model_known=True, source="turn",
        where={"$and": [{"ec_E4": True}, {"m_BADMODEL": True}]},
    )
    result = retrieve_chunks("E4 aa raha hai", [], entities, "demo")
    assert result.filter_used == "code"
    assert result.chunks[0].id == "code-only"
    assert result.best_sim == 1.0
