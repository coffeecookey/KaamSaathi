# Web search fallback step: when manual retrieval is weak, asks Tavily for
# up to WEB_MAX_RESULTS results so a step can still be drafted (UC-05).
# Never raises -- any failure just means no web results for this turn.
import logging
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import urlparse

from app import config
from app.core import tavily_client
from app.schemas import WebResult, WebSearchResult

logger = logging.getLogger(__name__)


def web_search(keywords: str, error_code: str | None, model: str | None) -> WebSearchResult:
    """Search the web for `keywords` plus any known model/error code.
    Returns up to WEB_MAX_RESULTS deduplicated results on success, or an
    empty, failed result on any Tavily error (timeout, rate limit, etc)."""
    query = _build_query(keywords, error_code, model)
    try:
        raw_results = _search_with_timeout(query)
    except Exception as exc:
        status = type(exc).__name__
        logger.warning("web_search_failed status=%s", status)
        return WebSearchResult(used=False, error=status)
    return WebSearchResult(results=_to_web_results(raw_results), used=True)


def _build_query(keywords: str, error_code: str | None, model: str | None) -> str:
    raw = f"{keywords} air conditioner {model or ''} {error_code or ''} troubleshooting"
    return " ".join(raw.split())[: config.WEB_QUERY_MAX_CHARS]


def _search_with_timeout(query: str) -> list[dict]:
    with ThreadPoolExecutor(max_workers=1) as pool:
        future = pool.submit(tavily_client.search, query, config.WEB_MAX_RESULTS)
        return future.result(timeout=config.WEB_SEARCH_TIMEOUT_S)


def _to_web_results(raw_results: list[dict]) -> list[WebResult]:
    results: list[WebResult] = []
    seen_urls: set[str] = set()
    for raw in raw_results:
        url = raw.get("url", "")
        content = (raw.get("content") or "")[: config.WEB_CONTENT_MAX_CHARS]
        if not url or url in seen_urls or len(content) < config.WEB_CONTENT_MIN_CHARS:
            continue
        seen_urls.add(url)
        results.append(WebResult(
            id=f"W{len(results) + 1}", title=raw.get("title", ""), url=url,
            domain=_domain(url), content=content,
        ))
        if len(results) == config.WEB_MAX_RESULTS:
            break
    return results


def _domain(url: str) -> str:
    return urlparse(url).netloc.removeprefix("www.")
