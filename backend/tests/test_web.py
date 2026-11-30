# UC-05 (web search fallback): unit tests on web_search, with
# tavily_client.search monkeypatched. No network involved.
from app import config
from app.core import tavily_client
from app.pipeline.web import web_search


def test_successful_search_numbers_and_dedupes_results(monkeypatch):
    monkeypatch.setattr(tavily_client, "search", lambda *_a, **_k: [
        {"title": "Fixing E4", "url": "https://forum.example.com/e4", "content": "x" * 100},
        {"title": "Duplicate", "url": "https://forum.example.com/e4", "content": "y" * 100},
        {"title": "Too short", "url": "https://other.example.com/e4", "content": "too short"},
        {"title": "AC manual", "url": "https://www.manuals.example.com/ac", "content": "z" * 100},
    ])
    result = web_search("E4 fan sensor", "E4", "AR18TY3QBUA")
    assert result.used is True
    assert result.error is None
    assert [r.id for r in result.results] == ["W1", "W2"]
    assert result.results[0].domain == "forum.example.com"
    assert result.results[1].domain == "manuals.example.com"  # www. stripped


def test_content_is_truncated_to_max_chars(monkeypatch):
    monkeypatch.setattr(tavily_client, "search", lambda *_a, **_k: [
        {"title": "Long", "url": "https://example.com/long", "content": "x" * 2000},
    ])
    result = web_search("keywords", None, None)
    assert len(result.results[0].content) == config.WEB_CONTENT_MAX_CHARS


def test_search_failure_returns_empty_results_with_error_code(monkeypatch):
    def _raise(*_a, **_k):
        raise TimeoutError("boom")

    monkeypatch.setattr(tavily_client, "search", _raise)
    result = web_search("keywords", None, None)
    assert result.used is False
    assert result.results == []
    assert result.error == "TimeoutError"


def test_query_is_built_from_keywords_model_and_error_code(monkeypatch):
    captured = {}

    def _fake_search(query, max_results):
        captured["query"] = query
        captured["max_results"] = max_results
        return []

    monkeypatch.setattr(tavily_client, "search", _fake_search)
    web_search("fan sensor fault", "E4", "AR18TY3QBUA")
    assert captured["query"] == "fan sensor fault air conditioner AR18TY3QBUA E4 troubleshooting"
    assert captured["max_results"] == config.WEB_MAX_RESULTS


def test_query_collapses_whitespace_when_model_and_code_are_missing(monkeypatch):
    captured = {}

    def _fake_search(query, _max_results):
        captured["query"] = query
        return []

    monkeypatch.setattr(tavily_client, "search", _fake_search)
    web_search("fan sensor fault", None, None)
    assert captured["query"] == "fan sensor fault air conditioner troubleshooting"
