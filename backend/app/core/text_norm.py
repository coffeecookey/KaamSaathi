# Transcript normalisation. `normalise()` is used only for emptiness/
# hallucination checks; `canonicalise_codes()` is used only by UC-03 entity
# extraction to line up Devanagari digits/letters with the error-code regex.
# Neither touches the raw transcript shown to the technician or sent on.
import re
import unicodedata


def normalise(text: str) -> str:
    """Lowercase, strip punctuation/diacritics and collapse whitespace, so
    hallucination phrases and empty strings can be matched reliably."""
    text = unicodedata.normalize("NFKC", text).strip().lower()
    text = re.sub(r"[^\w\s]", "", text, flags=re.UNICODE)
    return re.sub(r"\s+", " ", text).strip()


_DEVANAGARI_DIGITS = str.maketrans("०१२३४५६७८९", "0123456789")

# Longest token first, so "सीएच" (CH) isn't partially eaten by "एच" (H).
_DEVANAGARI_LETTER_NAMES = [
    ("सीएच", "CH"), ("एफ", "F"), ("एच", "H"), ("पी", "P"),
    ("यू", "U"), ("एल", "L"), ("ई", "E"), ("इ", "E"),
]


def canonicalise_codes(text: str) -> str:
    """Map Devanagari digits and error-code letter names (ई/एफ/एच/...) to
    their ASCII/Latin equivalents, so the UC-03 regexes can match either
    script. Everything else in `text` is left untouched."""
    text = text.translate(_DEVANAGARI_DIGITS)
    for devanagari, latin in _DEVANAGARI_LETTER_NAMES:
        text = text.replace(devanagari, latin)
    return text
