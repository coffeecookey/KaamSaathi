# Thin wrapper around the Groq SDK. Pipeline code never imports `groq`
# directly, so tests can monkeypatch `transcribe_audio` with a fake.
import time
from dataclasses import dataclass
from functools import lru_cache

import groq

from app import config
from app.core.errors import AppError


@dataclass
class GroqTranscription:
    text: str
    language: str | None
    avg_no_speech_prob: float | None


@lru_cache(maxsize=1)
def _client() -> groq.Groq:
    return groq.Groq(api_key=config.GROQ_API_KEY)


def _call_whisper(audio_bytes: bytes, filename: str) -> dict:
    response = _client().audio.transcriptions.create(
        model=config.STT_MODEL,
        file=(filename, audio_bytes),
        response_format="verbose_json",
        temperature=0,
        prompt=config.STT_PROMPT,
        timeout=config.STT_TIMEOUT_S,
    )
    return response.model_dump() if hasattr(response, "model_dump") else dict(response)

def transcribe_audio(audio_bytes: bytes, filename: str) -> GroqTranscription:
    """Call Groq Whisper on `audio_bytes`, retrying once on a 429 after a
    short wait. Raises AppError(RATE_LIMITED | STT_FAILED) on failure."""
    try:
        raw = _call_whisper(audio_bytes, filename)
    except groq.RateLimitError as exc:
        wait_s = min(_retry_after(exc), config.STT_RATE_LIMIT_RETRY_WAIT_S)
        time.sleep(wait_s)
        try:
            raw = _call_whisper(audio_bytes, filename)
        except groq.RateLimitError:
            raise AppError("RATE_LIMITED", 200, "error.RATE_LIMITED",
                            wait_s=str(config.STT_RATE_LIMIT_MESSAGE_WAIT_S)) from None
        except (groq.APITimeoutError, groq.APIStatusError) as exc2:
            raise AppError("STT_FAILED", 200, "error.STT_FAILED") from exc2
    except (groq.APITimeoutError, groq.APIStatusError) as exc:
        raise AppError("STT_FAILED", 200, "error.STT_FAILED") from exc

    segments = raw.get("segments") or []
    probs = [s.get("no_speech_prob") for s in segments if s.get("no_speech_prob") is not None]
    avg_prob = sum(probs) / len(probs) if probs else None
    return GroqTranscription(text=raw.get("text", ""), language=raw.get("language"), avg_no_speech_prob=avg_prob)


def _retry_after(exc: groq.RateLimitError) -> float:
    header = getattr(exc, "response", None)
    value = header.headers.get("retry-after") if header is not None else None
    try:
        return float(value) if value else config.STT_RATE_LIMIT_RETRY_WAIT_S
    except ValueError:
        return config.STT_RATE_LIMIT_RETRY_WAIT_S
