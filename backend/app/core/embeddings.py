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


def embed_passages(passages: list[str]) -> list[list[float]]:
    """Embed many "passage: ..."-prefixed chunk texts at once (UC-14), in
    batches of EMBED_PASSAGE_BATCH so a large manual doesn't load every
    vector into memory in one encode() call."""
    vectors = _model().encode(passages, batch_size=config.EMBED_PASSAGE_BATCH, normalize_embeddings=True)
    return vectors.tolist()
