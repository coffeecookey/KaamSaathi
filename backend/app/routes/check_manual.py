# POST /check-manual: validates the claim/quote, then hands off to
# verify.check_claim in a threadpool and returns its JSON result (UC-15).
import re

from fastapi import APIRouter
from fastapi.concurrency import run_in_threadpool

from app import config
from app.core import chroma_store
from app.core.errors import AppError
from app.pipeline.verify import check_claim
from app.schemas import CheckManualRequest, CheckManualResponse

router = APIRouter()


@router.post("/check-manual", response_model=CheckManualResponse)
async def check_manual(body: CheckManualRequest) -> CheckManualResponse:
    """Validate the request, then run UC-15's retrieval + fuzzy verification."""
    _validate_company(body.company)
    _validate_claim(body.claim)
    _validate_quote(body.quote)
    return await run_in_threadpool(check_claim, body.company, body.claim.strip(), _stripped(body.quote))


def _validate_company(company: str) -> None:
    if not re.match(config.COMPANY_SLUG_REGEX, company):
        raise AppError("INVALID_COMPANY", 400, "error.INVALID_COMPANY")
    chroma_store.get_collection(company)  # raises UNKNOWN_COMPANY if never ingested


def _validate_claim(claim: str) -> None:
    length = len(claim.strip())
    if length < config.CLAIM_MIN_CHARS:
        raise AppError("CLAIM_TOO_SHORT", 400, "error.CLAIM_TOO_SHORT")
    if length > config.CLAIM_MAX_CHARS:
        raise AppError("CLAIM_TOO_LONG", 400, "error.CLAIM_TOO_LONG")


def _validate_quote(quote: str | None) -> None:
    if quote is None:
        return
    length = len(quote.strip())
    if length and not (config.QUOTE_MIN_CHARS <= length <= config.QUOTE_MAX_CHARS):
        raise AppError("INVALID_REQUEST", 400, "error.INVALID_REQUEST")


def _stripped(quote: str | None) -> str | None:
    return quote.strip() if quote and quote.strip() else None
