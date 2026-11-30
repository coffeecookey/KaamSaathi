# Local embedding step: loads multilingual-e5-small once and turns query
# text into a normalised 384-dim vector for Chroma similarity search.
from functools import lru_cache

from app import config


@lru_cache(maxsize=1)
def _model():
    from sentence_transformers import SentenceTransformer  # heavy import, deferred

    return SentenceTransformer(config.EMBEDDING_MODEL)


def warm() -> None:
    """Load the embedding model into memory; called once at startup so the
    first real query isn't slowed down by a cold load."""
    _model()


def embed_query(query: str) -> list[float]:
    """Embed one "query: ..."-prefixed string into a normalised vector."""
    vector = _model().encode(query, normalize_embeddings=True)
    return vector.tolist()
