# Transcript normalisation used only for emptiness/hallucination checks.
# The raw transcript shown to the technician and sent downstream is never
# touched by this module.
import re
import unicodedata


def normalise(text: str) -> str:
    """Lowercase, strip punctuation/diacritics and collapse whitespace, so
    hallucination phrases and empty strings can be matched reliably."""
    text = unicodedata.normalize("NFKC", text).strip().lower()
    text = re.sub(r"[^\w\s]", "", text, flags=re.UNICODE)
    return re.sub(r"\s+", " ", text).strip()
