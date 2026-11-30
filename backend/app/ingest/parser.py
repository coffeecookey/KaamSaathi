# PDF parsing step: PyMuPDF extracts each page's text and the document's
# table of contents, and flags encrypted/oversized/scanned PDFs (UC-14).
import re

import fitz

from app import config
from app.core.errors import AppError
from app.schemas import ParsedPage, ParsedPdf

_HEADING_LINE = re.compile(r"^(?:[A-Z0-9 .,&'/-]{4,60}|(?:[A-Z][a-z]+(?:\s+[A-Z][a-z']*){0,7}))$")


def parse_pdf(pdf_bytes: bytes) -> ParsedPdf:
    """Open `pdf_bytes` with PyMuPDF and extract every page's text plus the
    TOC. Raises `AppError` for an encrypted, oversized or scanned PDF."""
    try:
        doc = fitz.open(stream=pdf_bytes, filetype="pdf")
    except Exception as exc:
        raise AppError("CORRUPT_PDF", 422, "error.CORRUPT_PDF") from exc

    if doc.needs_pass:
        raise AppError("ENCRYPTED_PDF", 422, "error.ENCRYPTED_PDF")
    if doc.page_count > config.PDF_MAX_PAGES:
        raise AppError("TOO_MANY_PAGES", 422, "error.TOO_MANY_PAGES")

    pages = _extract_pages(doc)
    _reject_if_scanned(pages)
    toc = [(level, title, page) for level, title, page in doc.get_toc()]
    _assign_sections(pages, toc)
    return ParsedPdf(pages=pages, page_count=doc.page_count, toc=toc, title=(doc.metadata or {}).get("title") or None)


def _extract_pages(doc: fitz.Document) -> list[ParsedPage]:
    pages = []
    for index in range(doc.page_count):
        text = doc[index].get_text("text", sort=True)
        pages.append(ParsedPage(page=index + 1, text=text, image_only=len(text.strip()) < config.MIN_TEXT_CHARS_PER_PAGE))
    return pages


def _reject_if_scanned(pages: list[ParsedPage]) -> None:
    image_only_count = sum(1 for p in pages if p.image_only)
    if pages and image_only_count / len(pages) >= config.SCANNED_PAGE_RATIO:
        raise AppError("SCANNED_PDF", 422, "error.SCANNED_PDF")


def _assign_sections(pages: list[ParsedPage], toc: list[tuple[int, str, int]]) -> None:
    """Section per page = the latest TOC entry (any level) whose page is <=
    this page; with no TOC, fall back to the nearest preceding short
    heading-shaped line found on or before this page (UC-14 step 6)."""
    if toc:
        _assign_sections_from_toc(pages, toc)
    else:
        _assign_sections_from_headings(pages)


def _assign_sections_from_toc(pages: list[ParsedPage], toc: list[tuple[int, str, int]]) -> None:
    ordered = sorted(toc, key=lambda entry: entry[2])
    current = ""
    toc_index = 0
    for page in pages:
        while toc_index < len(ordered) and ordered[toc_index][2] <= page.page:
            current = ordered[toc_index][1].strip()
            toc_index += 1
        page.section = current


def _assign_sections_from_headings(pages: list[ParsedPage]) -> None:
    current = ""
    for page in pages:
        heading = _last_heading_line(page.text)
        current = heading or current
        page.section = current


def _last_heading_line(text: str) -> str:
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    for line in reversed(lines):
        if len(line) <= 60 and not line.endswith((".", "?", "!")) and _HEADING_LINE.match(line):
            return line
    return ""
