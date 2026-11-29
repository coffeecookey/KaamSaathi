# Speech-to-text step: turns recorded audio into a transcript, and flags it
# as empty when there's nothing usable to pass downstream.
from app import config
from app.core import groq_client, text_norm
from app.schemas import TranscribeResult


def transcribe(audio_bytes: bytes, mime: str) -> TranscribeResult:
    """Transcribe `audio_bytes` with Groq Whisper and decide whether the
    result counts as empty (silence or a known hallucination phrase)."""
    filename = _filename_for_mime(mime)
    result = groq_client.transcribe_audio(audio_bytes, filename)
    normalised = text_norm.normalise(result.text)
    is_empty = _is_empty(normalised, result.avg_no_speech_prob)
    return TranscribeResult(transcript=result.text.strip(), language=result.language, is_empty=is_empty)


def _is_empty(normalised: str, avg_no_speech_prob: float | None) -> bool:
    if not normalised:
        return True
    if avg_no_speech_prob is not None and avg_no_speech_prob > config.STT_NO_SPEECH_PROB_THRESHOLD:
        return True
    return normalised in config.HALLUCINATION_PHRASES


def _filename_for_mime(mime: str) -> str:
    extension = {
        "audio/webm": "audio.webm",
        "audio/webm;codecs=opus": "audio.webm",
        "audio/mp4": "audio.mp4",
        "audio/ogg": "audio.ogg",
    }
    return extension.get(mime, "audio.webm")
