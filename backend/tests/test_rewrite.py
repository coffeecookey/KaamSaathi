# UC-04 (query rewrite): unit tests on rewrite_query, with
# groq_client.rewrite_keywords monkeypatched. No network involved.
from app.core import groq_client
from app.pipeline.rewrite import rewrite_query
from app.schemas import Entities, HistoryTurn


def test_successful_rewrite_uses_llm_keywords(monkeypatch):
    monkeypatch.setattr(groq_client, "rewrite_keywords", lambda *_a, **_k: "E4 error indoor fan sensor check")
    result = rewrite_query("abhi bhi E4 aa raha hai", [], Entities())
    assert result.keywords == "E4 error indoor fan sensor check"
    assert result.used_fallback is False


def test_rewrite_failure_falls_back_to_original_text(monkeypatch):
    monkeypatch.setattr(groq_client, "rewrite_keywords", lambda *_a, **_k: None)
    result = rewrite_query("abhi bhi E4 aa raha hai", [], Entities())
    assert result.keywords == "abhi bhi E4 aa raha hai"
    assert result.used_fallback is True


def test_empty_keywords_falls_back_to_original_text(monkeypatch):
    monkeypatch.setattr(groq_client, "rewrite_keywords", lambda *_a, **_k: "")
    result = rewrite_query("E4 error", [], Entities())
    assert result.keywords == "E4 error"
    assert result.used_fallback is True


def test_keywords_over_25_words_fall_back_to_original_text(monkeypatch):
    monkeypatch.setattr(groq_client, "rewrite_keywords", lambda *_a, **_k: " ".join(["word"] * 26))
    result = rewrite_query("E4 error", [], Entities())
    assert result.keywords == "E4 error"
    assert result.used_fallback is True


def test_prompt_includes_entities_and_recent_history(monkeypatch):
    captured = {}

    def _fake_rewrite_keywords(system_prompt, user_prompt):
        captured["system"] = system_prompt
        captured["user"] = user_prompt
        return "ok"

    monkeypatch.setattr(groq_client, "rewrite_keywords", _fake_rewrite_keywords)
    history = [HistoryTurn(role="technician", text="E4 aa raha hai"), HistoryTurn(role="assistant", text="Filter clean karo")]
    entities = Entities(model="AR18TY3QBUA", error_code="E4", source="turn")
    rewrite_query("abhi bhi aa raha hai", history, entities)
    assert "AR18TY3QBUA" in captured["user"]
    assert "E4" in captured["user"]
    assert "Filter clean karo" in captured["user"]
    assert "keywords" in captured["system"]
