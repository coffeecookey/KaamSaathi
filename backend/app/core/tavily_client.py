# Thin wrapper around the Tavily SDK. Pipeline code never imports `tavily`
# directly, so tests can monkeypatch `search` with a fake.
from functools import lru_cache

from tavily import TavilyClient

from app import config


@lru_cache(maxsize=1)
def _client() -> TavilyClient:
    return TavilyClient(api_key=config.TAVILY_API_KEY)


def search(query: str, max_results: int) -> list[dict]:
    """Run a basic Tavily web search for `query` and return its raw result
    dicts (UC-05). Raises on any Tavily/network failure; the caller decides
    how to handle that."""
    response = _client().search(
        query,
        search_depth="basic",
        max_results=max_results,
        include_answer=False,
        include_raw_content=False,
        timeout=config.WEB_SEARCH_TIMEOUT_S,
    )
    return response.get("results", [])
