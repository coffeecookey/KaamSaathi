# Thin wrapper around the Groq SDK. Pipeline code never imports `groq`
# directly, so tests can monkeypatch `transcribe_audio`/`rewrite_keywords`
# with fakes.
import json
import logging
import time
from dataclasses import dataclass
from functools import lru_cache

import groq

from app import config
from app.core.errors import AppError

logger = logging.getLogger(__name__)


@dataclass
class GroqTranscription:
    text: str
    language: str | None
    avg_no_speech_prob: float | None


@lru_cache(maxsize=1)
def _client() -> groq.Groq:
    return groq.Groq(api_key=config.GROQ_API_KEY)


def _call_whisper(audio_bytes: bytes, filename: str) -> dict:
    # Whisper's /translations endpoint always outputs English text, whatever
    # language the technician spoke -- this sidesteps Whisper's Hindi/Urdu
    # language-ID confusion, which otherwise sometimes returns Urdu script
    # for Hindi speech. It takes no `language` param: the source is always
    # auto-detected and the target is always English.
    response = _client().audio.translations.create(
        model=config.STT_MODEL,
        file=(filename, audio_bytes),
        response_format="verbose_json",
        temperature=0,
        prompt=config.STT_PROMPT,
        timeout=config.STT_TIMEOUT_S,
    )
    return response.model_dump() if hasattr(response, "model_dump") else dict(response)

def transcribe_audio(audio_bytes: bytes, filename: str) -> GroqTranscription:
    """Call Groq Whisper's translate task on `audio_bytes` so the transcript
    is always English, retrying once on a 429 after a short wait. Raises
    AppError(RATE_LIMITED | STT_FAILED) on failure."""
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


def rewrite_keywords(system_prompt: str, user_prompt: str) -> str | None:
    """Ask GROQ_REWRITE_MODEL for English search keywords in JSON mode,
    retrying once on a 5xx. Returns None (caller falls back to raw text) on
    any failure, per UC-04 -- rewrite is never allowed to break the turn."""
    try:
        return _parse_keywords(_call_rewrite(system_prompt, user_prompt))
    except groq.APIStatusError as exc:
        if exc.status_code < 500:
            logger.warning("rewrite call failed with %s", exc.status_code)
            return None
        return _retry_rewrite_once(system_prompt, user_prompt)
    except Exception:
        logger.exception("rewrite call failed")
        return None


def _retry_rewrite_once(system_prompt: str, user_prompt: str) -> str | None:
    try:
        return _parse_keywords(_call_rewrite(system_prompt, user_prompt))
    except Exception:
        logger.exception("rewrite retry failed")
        return None


def _call_rewrite(system_prompt: str, user_prompt: str) -> str:
    response = _client().chat.completions.create(
        model=config.GROQ_REWRITE_MODEL,
        messages=[
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ],
        response_format={"type": "json_object"},
        temperature=config.REWRITE_TEMPERATURE,
        max_tokens=config.REWRITE_MAX_TOKENS,
        timeout=config.REWRITE_TIMEOUT_S,
    )
    return response.choices[0].message.content


def _parse_keywords(raw: str) -> str:
    keywords = json.loads(raw)["keywords"]
    if not isinstance(keywords, str):
        raise ValueError("keywords must be a string")
    return keywords


def draft_completion(system_prompt: str, user_prompt: str) -> str:
    """Call GROQ_DRAFT_MODEL in JSON mode for the UC-06 draft step, retrying
    once on a 429 after a short wait. Raises AppError(RATE_LIMITED |
    LLM_FAILED) on failure; JSON-validity retries are draft.py's job."""
    try:
        return _call_draft(system_prompt, user_prompt)
    except groq.RateLimitError as exc:
        wait_s = min(_retry_after(exc), config.DRAFT_RATE_LIMIT_RETRY_WAIT_S)
        time.sleep(wait_s)
        try:
            return _call_draft(system_prompt, user_prompt)
        except groq.RateLimitError:
            raise AppError("RATE_LIMITED", 200, "error.RATE_LIMITED",
                            wait_s=str(config.DRAFT_RATE_LIMIT_MESSAGE_WAIT_S)) from None
        except (groq.APITimeoutError, groq.APIStatusError) as exc2:
            raise _draft_failure(exc2) from exc2
    except (groq.APITimeoutError, groq.APIStatusError) as exc:
        raise _draft_failure(exc) from exc


def _draft_failure(exc: Exception) -> AppError:
    """UC-16 edge case 4: a set-but-invalid key fails with 401, which is a
    distinct, non-retryable error from a generic draft failure."""
    if getattr(exc, "status_code", None) == 401:
        return AppError("LLM_AUTH", 200, "error.LLM_AUTH")
    return AppError("LLM_FAILED", 200, "error.LLM_FAILED")


def _call_draft(system_prompt: str, user_prompt: str) -> str:
    response = _client().chat.completions.create(
        model=config.GROQ_DRAFT_MODEL,
        messages=[
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ],
        response_format={"type": "json_object"},
        temperature=config.DRAFT_TEMPERATURE,
        max_tokens=config.DRAFT_MAX_TOKENS,
        timeout=config.DRAFT_TIMEOUT_S,
    )
    return response.choices[0].message.content


def _retry_after(exc: groq.RateLimitError) -> float:
    header = getattr(exc, "response", None)
    value = header.headers.get("retry-after") if header is not None else None
    try:
        return float(value) if value else config.STT_RATE_LIMIT_RETRY_WAIT_S
    except ValueError:
        return config.STT_RATE_LIMIT_RETRY_WAIT_S
