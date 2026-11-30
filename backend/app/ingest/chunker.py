# Chunking step: splits each parsed page into paragraph-packed pieces of
# at most CHUNK_CHARS, with CHUNK_OVERLAP repeated between pieces, never
# crossing a page boundary so every citation has one exact page (UC-14).
import re

from app import config
from app.schemas import ParsedPage, RawChunk

_BLANK_LINE = re.compile(r"\n\s*\n+")
_SENTENCE_ENDS = (". ", "। ", "? ", "! ")  # Devanagari full stop (।) included


def chunk_pages(pages: list[ParsedPage]) -> list[RawChunk]:
    """Pack each non-image-only page's text into CHUNK_CHARS-sized pieces,
    merging any piece under CHUNK_MIN_MERGE_CHARS into the previous one."""
    chunks = []
    for page in pages:
        if page.image_only:
            continue
        for index, text in enumerate(_merge_short(_pack_page(page.text))):
            chunks.append(RawChunk(page=page.page, section=page.section, chunk_index=index, text=text))
    return chunks


def _pack_page(text: str) -> list[str]:
    paragraphs = [p.strip() for p in _BLANK_LINE.split(text) if p.strip()]
    pieces: list[str] = []
    buffer = ""
    for paragraph in paragraphs:
        if len(paragraph) > config.CHUNK_CHARS:
            buffer = _flush(pieces, buffer)
            pieces.extend(_split_long_paragraph(paragraph))
            continue
        buffer = _append_paragraph(pieces, buffer, paragraph)
    if buffer:
        pieces.append(buffer)
    return pieces


def _append_paragraph(pieces: list[str], buffer: str, paragraph: str) -> str:
    candidate = f"{buffer}\n\n{paragraph}" if buffer else paragraph
    if len(candidate) <= config.CHUNK_CHARS:
        return candidate
    pieces.append(buffer)
    overlap = buffer[-config.CHUNK_OVERLAP :]
    next_buffer = f"{overlap}\n\n{paragraph}"
    return next_buffer if len(next_buffer) <= config.CHUNK_CHARS else paragraph


def _flush(pieces: list[str], buffer: str) -> str:
    if buffer:
        pieces.append(buffer)
    return ""


def _split_long_paragraph(paragraph: str) -> list[str]:
    """A paragraph over CHUNK_CHARS is packed sentence by sentence, then
    hard-split if even one sentence is still too long."""
    sentences = _split_sentences(paragraph)
    pieces: list[str] = []
    buffer = ""
    for sentence in sentences:
        candidate = f"{buffer} {sentence}".strip() if buffer else sentence
        if len(candidate) <= config.CHUNK_CHARS:
            buffer = candidate
            continue
        if buffer:
            pieces.append(buffer)
        pieces.extend(_hard_split(sentence) if len(sentence) > config.CHUNK_CHARS else [sentence])
        buffer = "" if len(sentence) > config.CHUNK_CHARS else sentence
    if buffer:
        pieces.append(buffer)
    return pieces


def _split_sentences(text: str) -> list[str]:
    pattern = "|".join(re.escape(end) for end in _SENTENCE_ENDS)
    parts = re.split(f"(?<=({pattern}))", text)
    return [p for p in parts if p.strip()]


def _hard_split(text: str) -> list[str]:
    size = config.CHUNK_CHARS
    return [text[i : i + size] for i in range(0, len(text), size)]


def _merge_short(pieces: list[str]) -> list[str]:
    merged: list[str] = []
    for piece in pieces:
        if merged and len(piece) < config.CHUNK_MIN_MERGE_CHARS:
            merged[-1] = f"{merged[-1]}\n\n{piece}"
        else:
            merged.append(piece)
    return merged
