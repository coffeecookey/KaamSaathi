#!/usr/bin/env python3
# Pre-downloads multilingual-e5-small into the HF cache and embeds one test
# sentence, so the Docker image and `make setup` both work offline
# afterwards (UC-18). Deliberately standalone (no `app` import): the
# Docker build runs this before `backend/` is copied into the image, so the
# model layer can be cached independently of backend code changes.
# EMBED_MODEL must match backend/app/config.py's EMBEDDING_MODEL.
EMBED_MODEL = "intfloat/multilingual-e5-small"


def main() -> int:
    try:
        from sentence_transformers import SentenceTransformer

        model = SentenceTransformer(EMBED_MODEL)
        model.encode("query: test", normalize_embeddings=True)
    except Exception as exc:
        print(f"Could not download multilingual-e5-small. Check internet and rerun make setup. ({exc})")
        return 1
    print("multilingual-e5-small ready.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
