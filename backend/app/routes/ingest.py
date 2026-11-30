# POST /ingest: validates the PDF upload, then hands off to indexer.ingest_pdf
# in a threadpool and returns its JSON result. No business logic here.
import re

from fastapi import APIRouter, Form, Request, UploadFile
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import JSONResponse

from app import config
from app.core.errors import AppError
from app.ingest.indexer import ingest_pdf

router = APIRouter()


@router.post("/ingest")
async def ingest(
    request: Request,
    file: UploadFile | None = None,
    company: str = Form(config.COMPANY_DEFAULT),
    models: str = Form(""),
    manual_name: str | None = Form(None),
):
    """Validate the upload, index it (UC-13/14) and return the result JSON."""
    _check_content_length(request)
    if file is None:
        raise AppError("NO_FILE", 400, "error.NO_FILE")
    company = _validate_company(company)
    model_list = _validate_models(models)

    pdf_bytes = await file.read()
    _validate_pdf_bytes(pdf_bytes)

    fallback_name = (file.filename or "manual").removesuffix(".pdf")
    name = (manual_name or "").strip()[: config.MANUAL_NAME_MAX_CHARS] or None
    result = await run_in_threadpool(ingest_pdf, pdf_bytes, company, model_list, name, fallback_name)
    status_code = 201 if result.status == "indexed" else 200
    return JSONResponse(status_code=status_code, content=result.model_dump())


def _check_content_length(request: Request) -> None:
    content_length = request.headers.get("content-length")
    if content_length and int(content_length) > config.PDF_MAX_BYTES:
        raise AppError("PDF_TOO_LARGE", 413, "error.PDF_TOO_LARGE")


def _validate_company(company: str) -> str:
    if not re.match(config.COMPANY_SLUG_REGEX, company):
        raise AppError("INVALID_COMPANY", 400, "error.INVALID_COMPANY")
    return company


def _validate_models(models_field: str) -> list[str]:
    raw = [m.strip() for m in models_field.split(",") if m.strip()]
    if len(raw) > config.MAX_MODELS_PER_MANUAL or any(not re.match(config.MODEL_NUMBER_PATTERN, m) for m in raw):
        raise AppError("INVALID_MODELS", 400, "error.INVALID_MODELS")
    return raw


def _validate_pdf_bytes(pdf_bytes: bytes) -> None:
    if len(pdf_bytes) > config.PDF_MAX_BYTES:
        raise AppError("PDF_TOO_LARGE", 413, "error.PDF_TOO_LARGE")
    if not pdf_bytes.startswith(b"%PDF-"):
        raise AppError("NOT_A_PDF", 415, "error.NOT_A_PDF")
