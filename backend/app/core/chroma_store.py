# Chroma persistent client and per-company collection lookup. Pipeline code
# only reaches Chroma through here, so tests can point it at a temp dir.
import logging
import threading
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

_locks_guard = threading.Lock()
_collection_locks: dict[str, threading.Lock] = {}


@lru_cache(maxsize=1)
def _client() -> chromadb.ClientAPI:
    return chromadb.PersistentClient(path=config.CHROMA_DIR, settings=Settings(anonymized_telemetry=False))


def collection_name(company: str) -> str:
    """`company_<slug>` -- the Chroma collection name for a company slug."""
    return f"{config.CHROMA_COLLECTION_PREFIX}{company}"


def get_collection(company: str) -> Collection:
    """Look up the company_<slug> Chroma collection; raises
    AppError(UNKNOWN_COMPANY) if it hasn't been ingested yet (UC-04)."""
    try:
        return _client().get_collection(collection_name(company))
    except InvalidCollectionException as exc:
        raise AppError("UNKNOWN_COMPANY", 404, "error.UNKNOWN_COMPANY") from exc


def get_or_create_collection(company: str) -> Collection:
    """UC-14: look up `company_<slug>`, creating it (cosine space) the first
    time anyone uploads a manual for that company."""
    return _client().get_or_create_collection(
        collection_name(company), metadata={"hnsw:space": "cosine"}
    )


def delete_collection(company: str) -> None:
    """UC-19 `--reset`: drop `company_<slug>` so it can be rebuilt from
    scratch; a no-op if it doesn't exist yet."""
    try:
        _client().delete_collection(collection_name(company))
    except (InvalidCollectionException, ValueError):
        pass


def lock_for(company: str) -> threading.Lock:
    """One lock per company collection, so two concurrent uploads to the same
    company serialise their upserts (UC-13 edge case 7) without blocking
    uploads to a different company."""
    with _locks_guard:
        return _collection_locks.setdefault(company, threading.Lock())


def list_companies() -> list[str]:
    """Company slugs with a collection in this Chroma dir (UC-18 startup
    banner): every collection name under `COLLECTION_PREFIX`, slug only."""
    prefix = config.CHROMA_COLLECTION_PREFIX
    return sorted(c.name.removeprefix(prefix) for c in _client().list_collections() if c.name.startswith(prefix))
