# Ingest step: turns one PDF into chunks and stores them in the company's
# Chroma collection. Shared by POST /ingest and scripts/build_index.py
# (UC-13, UC-14).
import hashlib
import json
import logging
import time

from app import config
from app.core import chroma_store, embeddings
from app.core.chroma_store import Collection
from app.core.errors import AppError
from app.ingest import chunker, metadata, parser
from app.schemas import ChunkRecord, IngestResponse, ParsedPdf

logger = logging.getLogger(__name__)


def ingest_pdf(
    pdf_bytes: bytes, company: str, models: list[str], manual_name: str | None, fallback_name: str
) -> IngestResponse:
    """Parse, tag, embed and store one PDF's chunks in `company_<company>`
    (UC-14). Returns a `duplicate` result unchanged if this exact file (by
    content hash) was already indexed."""
    started = time.monotonic()
    manual_id = hashlib.sha256(pdf_bytes).hexdigest()[:16]
    collection = chroma_store.get_or_create_collection(company)

    existing = _find_duplicate(collection, manual_id)
    if existing is not None:
        return _duplicate_response(existing, company, started)

    parsed = parser.parse_pdf(pdf_bytes)
    name = manual_name or parsed.title or fallback_name
    _require_ac_manual(parsed)
    chunk_records = _build_chunks(parsed, manual_id, name, company, models)

    with chroma_store.lock_for(company):
        _upsert(collection, chunk_records)
        _update_collection_summary(collection, manual_id, name, parsed, chunk_records)

    return _success_response(company, manual_id, name, parsed, chunk_records, started)


def _find_duplicate(collection: Collection, manual_id: str) -> dict | None:
    rows = collection.get(where={"manual_id": manual_id}, limit=1)
    if not rows["ids"]:
        return None
    raw = collection.metadata.get(f"manual_{manual_id}")
    return json.loads(raw) if raw else {"manual_id": manual_id, "manual_name": "", "pages": 0, "pages_indexed": 0, "chunks": 0, "models": [], "error_codes_found": []}


def _require_ac_manual(parsed: ParsedPdf) -> None:
    full_text = "\n".join(p.text for p in parsed.pages)
    if metadata.count_ac_terms(full_text) < config.AC_TERMS_MIN_DISTINCT:
        raise AppError("NOT_AC_MANUAL", 422, "error.NOT_AC_MANUAL")


def _build_chunks(parsed: ParsedPdf, manual_id: str, name: str, company: str, models: list[str]) -> list[ChunkRecord]:
    manual_models = metadata.resolve_manual_models(models, parsed.pages)
    raw_chunks = chunker.chunk_pages(parsed.pages)
    return [metadata.build_chunk_record(raw, manual_id, name, company, manual_models) for raw in raw_chunks]


def _upsert(collection: Collection, chunk_records: list[ChunkRecord]) -> None:
    try:
        for start in range(0, len(chunk_records), config.UPSERT_BATCH):
            batch = chunk_records[start : start + config.UPSERT_BATCH]
            vectors = embeddings.embed_passages([f"passage: {c.text}" for c in batch])
            collection.upsert(ids=[c.id for c in batch], embeddings=vectors, documents=[c.text for c in batch], metadatas=[c.metadata for c in batch])
    except AppError:
        raise
    except Exception as exc:
        raise AppError("INDEX_WRITE_FAILED", 500, "error.INDEX_WRITE_FAILED") from exc


def _update_collection_summary(
    collection: Collection, manual_id: str, name: str, parsed: ParsedPdf, chunk_records: list[ChunkRecord]
) -> None:
    error_codes = sorted({key.removeprefix("ec_") for c in chunk_records for key in c.metadata if key.startswith("ec_")})
    models = sorted({key.removeprefix("m_") for c in chunk_records for key in c.metadata if key.startswith("m_")})
    pages_indexed = len({c.metadata["page"] for c in chunk_records})
    summary = {
        "manual_id": manual_id, "manual_name": name, "pages": parsed.page_count, "pages_indexed": pages_indexed,
        "chunks": len(chunk_records), "models": models, "error_codes_found": error_codes,
    }
    # Chroma rejects a `modify()` that even repeats the existing hnsw:space
    # value, treating it as an (unsupported) attempt to change it.
    merged_meta = {k: v for k, v in (collection.metadata or {}).items() if not k.startswith("hnsw:")}
    merged_models = sorted(set(merged_meta.get("models", "").split(",")) - {""} | set(models))
    merged_meta.update({
        "models": ",".join(merged_models),
        "manual_count": int(merged_meta.get("manual_count", 0)) + 1,
        f"manual_{manual_id}": json.dumps(summary),
    })
    collection.modify(metadata=merged_meta)


def _duplicate_response(summary: dict, company: str, started: float) -> IngestResponse:
    return IngestResponse(
        status="duplicate", manual_id=summary["manual_id"], manual_name=summary["manual_name"], company=company,
        collection=chroma_store.collection_name(company), pages=summary["pages"], pages_indexed=summary["pages_indexed"],
        chunks=summary["chunks"], models=summary["models"], error_codes_found=summary["error_codes_found"],
        warnings=[], took_ms=round((time.monotonic() - started) * 1000), demo_mode=config.DEMO_MODE,
    )


def _success_response(
    company: str, manual_id: str, name: str, parsed: ParsedPdf, chunk_records: list[ChunkRecord], started: float
) -> IngestResponse:
    error_codes = sorted({key.removeprefix("ec_") for c in chunk_records for key in c.metadata if key.startswith("ec_")})
    models = sorted({key.removeprefix("m_") for c in chunk_records for key in c.metadata if key.startswith("m_")})
    pages_indexed = len({c.metadata["page"] for c in chunk_records})
    skipped = parsed.page_count - pages_indexed
    warnings = [f"{skipped} pages had no text (images) and were skipped."] if skipped else []
    return IngestResponse(
        status="indexed", manual_id=manual_id, manual_name=name, company=company,
        collection=chroma_store.collection_name(company), pages=parsed.page_count, pages_indexed=pages_indexed,
        chunks=len(chunk_records), models=models, error_codes_found=error_codes, warnings=warnings,
        took_ms=round((time.monotonic() - started) * 1000), demo_mode=config.DEMO_MODE,
    )
