# Retrieval step: rewrites the turn into keywords, embeds them, and queries
# the company's Chroma collection -- filtered by UC-03 entities first, falling
# back to an unfiltered search -- to find the manual chunks worth drafting
# from (UC-04).
from app import config
from app.core import chroma_store, embeddings
from app.core.chroma_store import Collection
from app.core.errors import AppError
from app.pipeline.rewrite import rewrite_query
from app.schemas import Chunk, Entities, HistoryTurn, RetrievalResult


def retrieve_chunks(text: str, history: list[HistoryTurn], entities: Entities, company: str) -> RetrievalResult:
    """Rewrite the turn into keywords, embed them, and search the company's
    manual for the best-matching chunks, applying the UC-04 filter/fallback
    and model-filter mitigation rules."""
    rewrite = rewrite_query(text, history, entities)
    vector = embeddings.embed_query(_query_string(rewrite.keywords, entities.error_code))
    collection = chroma_store.get_collection(company)

    chunks, filter_used = _search(collection, vector, entities.where)
    chunks, filter_used = _mitigate_model_filter(collection, vector, entities, chunks, filter_used)

    best_sim = chunks[0].similarity if chunks else 0.0
    return RetrievalResult(
        keywords=rewrite.keywords,
        chunks=chunks,
        best_sim=best_sim,
        weak=not chunks or best_sim < config.WEAK_SIM_THRESHOLD,
        filter_used=filter_used,
        rewrite_fallback=rewrite.used_fallback,
        collection_count=collection.count(),
    )


def retrieve_by_text(company: str, text: str, where: dict | None) -> list[Chunk]:
    """UC-15's no-rewrite retrieval: embed `text` directly (no LLM keyword
    rewrite) and search, filtered by `where` first, falling back to an
    unfiltered search if the filter finds nothing."""
    vector = embeddings.embed_query(f"query: {text}")
    collection = chroma_store.get_collection(company)
    try:
        chunks, _ = _search(collection, vector, where)
    except AppError as error:
        # /check-manual is a synchronous JSON endpoint (A.8: 500), unlike
        # /chat's streaming context where this code rides an SSE `error`.
        raise AppError(error.code, 500, error.message_key) from error
    return chunks


def _query_string(keywords: str, error_code: str | None) -> str:
    suffix = f" {error_code}" if error_code else ""
    return f"query: {keywords}{suffix}"


def _search(collection: Collection, vector: list[float], where: dict | None) -> tuple[list[Chunk], str]:
    if not where:
        return _run_query(collection, vector, None), "none"
    chunks = _run_query(collection, vector, where)
    if chunks:
        return chunks, _filter_label(where)
    return _run_query(collection, vector, None), "unfiltered_fallback"


def _run_query(collection: Collection, vector: list[float], where: dict | None) -> list[Chunk]:
    kwargs = {"query_embeddings": [vector], "n_results": config.TOP_K, "include": ["documents", "metadatas", "distances"]}
    if where:
        kwargs["where"] = where
    try:
        result = collection.query(**kwargs)
    except Exception as exc:
        raise AppError("INDEX_UNAVAILABLE", 200, "error.INDEX_UNAVAILABLE") from exc
    return _to_chunks(result)


def _to_chunks(result: dict) -> list[Chunk]:
    chunks = []
    rows = zip(result["ids"][0], result["documents"][0], result["metadatas"][0], result["distances"][0])
    for chunk_id, doc, meta, distance in rows:
        similarity = 1 - distance
        if similarity < config.MIN_CHUNK_SIM:
            continue
        chunks.append(Chunk(
            id=chunk_id, text=doc, manual_name=meta.get("manual_name", ""),
            page=meta.get("page"), section=meta.get("section"), similarity=similarity,
        ))
    return chunks


def _filter_label(where: dict) -> str:
    if "$and" in where:
        return "model+code"
    key = next(iter(where))
    return "code" if key.startswith("ec_") else "model"


def _mitigate_model_filter(
    collection: Collection, vector: list[float], entities: Entities, chunks: list[Chunk], filter_used: str
) -> tuple[list[Chunk], str]:
    """A model filter can exclude the right manual (wrong model given). If
    the filtered best similarity is weak, re-run code-only then unfiltered
    and keep whichever set scored higher (UC-04 edge case)."""
    best_sim = chunks[0].similarity if chunks else 0.0
    if filter_used not in ("model", "model+code") or best_sim >= config.WEAK_SIM_THRESHOLD:
        return chunks, filter_used

    candidates = [(chunks, filter_used)]
    if filter_used == "model+code" and entities.error_code:
        code_only = _run_query(collection, vector, {f"ec_{entities.error_code}": True})
        candidates.append((code_only, "code"))
    candidates.append((_run_query(collection, vector, None), "unfiltered_fallback"))
    return max(candidates, key=lambda pair: pair[0][0].similarity if pair[0] else 0.0)
