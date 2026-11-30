#!/usr/bin/env python3
# Rebuilds data/chroma_db/<company> from the PDFs in data/manuals/<company>/,
# using the same ingest_pdf() as POST /ingest, and writes BUILD_INFO.json
# (UC-19).
import argparse
import json
import sys
from datetime import UTC, datetime
from importlib.metadata import version
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT / "backend"))

from app import config  # noqa: E402
from app.core import chroma_store  # noqa: E402
from app.core.errors import AppError  # noqa: E402
from app.ingest.indexer import ingest_pdf  # noqa: E402


def main() -> int:
    args = _parse_args()
    if args.reset:
        chroma_store.delete_collection(args.company)

    pdf_paths = sorted(args.dir.glob("*.pdf"))
    if not pdf_paths:
        print(f"No PDFs in {args.dir}")
        return 1

    models = [m.strip() for m in args.models.split(",") if m.strip()] if args.models else []
    manuals = _index_all(pdf_paths, args.company, models)
    if not manuals:
        print("No PDFs were indexed (all were skipped).")
        return 1

    _write_build_info(args.company, manuals)
    return 0


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Rebuild a company's Chroma index from its manual PDFs.")
    parser.add_argument("--company", default=config.COMPANY_DEFAULT)
    parser.add_argument("--dir", type=Path, default=None)
    parser.add_argument("--reset", action="store_true")
    parser.add_argument("--models", default="")
    args = parser.parse_args()
    args.dir = args.dir or REPO_ROOT / "data" / "manuals" / args.company
    return args


def _index_all(pdf_paths: list[Path], company: str, models: list[str]) -> list[dict]:
    manuals = []
    for path in pdf_paths:
        try:
            result = ingest_pdf(path.read_bytes(), company, models, None, path.stem)
        except AppError as error:
            print(f"SKIP {path.name}: {error.code}")
            continue
        print(f"{path.name}: {result.pages} pages, {result.chunks} chunks, codes {result.error_codes_found}")
        manuals.append({"file": path.name, "manual_id": result.manual_id, "pages": result.pages, "chunks": result.chunks})
    return manuals


def _write_build_info(company: str, manuals: list[dict]) -> None:
    info = {
        "chromadb_version": version("chromadb"),
        "embed_model": config.EMBEDDING_MODEL,
        "built_at": datetime.now(UTC).isoformat(),
        "company": company,
        "manuals": manuals,
    }
    Path(config.BUILD_INFO_PATH).write_text(json.dumps(info, indent=2), encoding="utf-8")
    print(f"wrote {config.BUILD_INFO_PATH}")


if __name__ == "__main__":
    raise SystemExit(main())
