# Chroma persistent client and per-company collection lookup. Pipeline code
# only reaches Chroma through here, so tests can point it at a temp dir.
import logging
from functools import lru_cache

import chromadb
from chromadb.api.models.Collection import Collection
from chromadb.config import Settings
from chromadb.errors import InvalidCollectionException

from app import config
from app.core.errors import AppError

# posthog's capture() signature doesn't match this chromadb release; it fails
# locally (no network reached) but logs a warning on every call otherwise.
logging.getLogger("chromadb.telemetry.product.posthog").setLevel(logging.CRITICAL)


@lru_cache(maxsize=1)
def _client() -> chromadb.ClientAPI:
    return chromadb.PersistentClient(path=config.CHROMA_DIR, settings=Settings(anonymized_telemetry=False))


def get_collection(company: str) -> Collection:
    """Look up the company_<slug> Chroma collection; raises
    AppError(UNKNOWN_COMPANY) if it hasn't been ingested yet (UC-04)."""
    try:
        return _client().get_collection(f"{config.CHROMA_COLLECTION_PREFIX}{company}")
    except InvalidCollectionException as exc:
        raise AppError("UNKNOWN_COMPANY", 404, "error.UNKNOWN_COMPANY") from exc
