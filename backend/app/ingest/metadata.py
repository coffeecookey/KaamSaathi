# Metadata step: works out a manual's model numbers, and builds the Chroma
# metadata dict (page, section, models, ec_*/m_* tags) for each chunk (UC-14).
import re

from app import config
from app.pipeline.extract import find_error_codes, find_model_tokens
from app.schemas import ChunkRecord, ParsedPage, RawChunk

_FOOTER_LINE = re.compile(r"(?mi)^[ \t]*p(?:age)?\.?\s*\d+[ \t]*$")


def resolve_manual_models(user_models: list[str], pages: list[ParsedPage]) -> list[str]:
    """Union of the uploader's typed model numbers and model-shaped tokens
    found on the first METADATA_MODEL_SCAN_PAGES pages, deduplicated and
    capped at MAX_MODELS_PER_MANUAL (UC-14 step 6)."""
    scanned_text = "\n".join(p.text for p in pages[: config.METADATA_MODEL_SCAN_PAGES])
    found = find_model_tokens(scanned_text)
    models = list(dict.fromkeys([*user_models, *found]))
    return models[: config.MAX_MODELS_PER_MANUAL]


def build_chunk_record(raw: RawChunk, manual_id: str, manual_name: str, company: str, models: list[str]) -> ChunkRecord:
    """Turn one `RawChunk` into a `ChunkRecord` ready for `collection.upsert`:
    its Chroma id and a metadata dict tagging page, section, every manual
    model (`m_*`) and every error code mentioned in this chunk (`ec_*`)."""
    chunk_id = f"{manual_id}:{raw.page}:{raw.chunk_index}"
    metadata: dict[str, str | int | bool] = {
        "manual_id": manual_id,
        "manual_name": manual_name,
        "company": company,
        "page": raw.page,
        "section": raw.section,
        "chunk_index": raw.chunk_index,
        "models": ",".join(models),
        "source": "manual",
    }
    for code in find_error_codes(_FOOTER_LINE.sub("", raw.text)):
        metadata[f"ec_{code}"] = True
    for model in models:
        metadata[f"m_{_model_slug(model)}"] = True
    return ChunkRecord(id=chunk_id, text=raw.text, metadata=metadata)


def _model_slug(model: str) -> str:
    return re.sub(r"[^A-Za-z0-9]", "", model).upper()


def count_ac_terms(full_text: str) -> int:
    """How many distinct AC_TERMS appear in `full_text` (UC-13 edge case 6):
    fewer than AC_TERMS_MIN_DISTINCT means the PDF is rejected as not an AC
    manual."""
    lowered = full_text.lower()
    return sum(1 for term in config.AC_TERMS if term in lowered)
