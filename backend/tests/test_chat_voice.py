# UC-01 (ask by voice): /chat validation, transcription and the SSE events
# it emits. Uses the fake_groq fixture; no real audio or network involved.
from app import config
from tests.conftest import read_sse

FORM = {"session_id": "11111111-1111-4111-8111-111111111111", "company": "demo", "history": "[]"}


def test_missing_audio_and_text_returns_empty_input(client):
    response = client.post("/chat", data=FORM)
    assert response.status_code == 400
    assert response.json()["code"] == "EMPTY_INPUT"


def test_audio_over_5mb_returns_413(client):
    big_audio = b"0" * (config.AUDIO_MAX_BYTES + 1)
    files = {"audio": ("clip.webm", big_audio, "audio/webm")}
    response = client.post("/chat", data=FORM, files=files)
    assert response.status_code == 413
    assert response.json()["code"] == "AUDIO_TOO_LARGE"


def test_wrong_mime_returns_415(client):
    files = {"audio": ("clip.txt", b"not audio", "text/plain")}
    response = client.post("/chat", data=FORM, files=files)
    assert response.status_code == 415
    assert response.json()["code"] == "UNSUPPORTED_AUDIO"


def test_valid_audio_emits_meta_with_transcript(client, fake_groq):
    fake_groq.set(text="AC mein E4 error aa raha hai", language="hi")
    files = {"audio": ("clip.webm", b"fake-audio-bytes", "audio/webm")}
    response = client.post("/chat", data=FORM, files=files)
    assert response.status_code == 200
    events = read_sse(response.text)
    assert events[0] == {
        "event": "meta", "type": "meta", "transcript": "AC mein E4 error aa raha hai",
        "stt_language": "hi", "input_mode": "voice",
        "entities": {
            "model": None, "model_known": False, "error_code": "E4",
            "source": "turn", "where": {"ec_E4": True}, "all_codes": ["E4"],
        },
    }


def test_empty_transcript_emits_error_and_no_meta(client, fake_groq):
    fake_groq.set(text="", language=None, avg_no_speech_prob=0.9)
    files = {"audio": ("clip.webm", b"silence", "audio/webm")}
    response = client.post("/chat", data=FORM, files=files)
    events = read_sse(response.text)
    assert events == [{"event": "error", "type": "error", "code": "EMPTY_TRANSCRIPT",
                        "message": "Couldn't hear that clearly. Speak again or type.", "retryable": False}]


def test_hallucination_phrase_counts_as_empty_transcript(client, fake_groq):
    fake_groq.set(text="Thank you for watching", language="en", avg_no_speech_prob=0.1)
    files = {"audio": ("clip.webm", b"noise", "audio/webm")}
    response = client.post("/chat", data=FORM, files=files)
    events = read_sse(response.text)
    assert events[0]["code"] == "EMPTY_TRANSCRIPT"


def test_stt_failed_is_retryable(client, fake_groq):
    from app.core.errors import AppError
    fake_groq.fail_with(AppError("STT_FAILED", 200, "error.STT_FAILED"))
    files = {"audio": ("clip.webm", b"bytes", "audio/webm")}
    response = client.post("/chat", data=FORM, files=files)
    events = read_sse(response.text)
    assert events == [{"event": "error", "type": "error", "code": "STT_FAILED",
                        "message": "Couldn't convert speech to text. Speak again or type.", "retryable": True}]


def test_rate_limited_is_retryable_with_wait_message(client, fake_groq):
    from app.core.errors import AppError
    fake_groq.fail_with(AppError("RATE_LIMITED", 200, "error.RATE_LIMITED", wait_s="10"))
    files = {"audio": ("clip.webm", b"bytes", "audio/webm")}
    response = client.post("/chat", data=FORM, files=files)
    events = read_sse(response.text)
    assert events[0]["code"] == "RATE_LIMITED"
    assert events[0]["message"] == "Server is busy. Try again in 10 seconds."
    assert events[0]["retryable"] is True


def test_voice_in_demo_mode_returns_stt_unavailable(client, monkeypatch):
    monkeypatch.setattr(config, "DEMO_MODE", True)
    files = {"audio": ("clip.webm", b"bytes", "audio/webm")}
    response = client.post("/chat", data=FORM, files=files)
    events = read_sse(response.text)
    assert events == [{"event": "error", "type": "error", "code": "STT_UNAVAILABLE",
                        "message": "Voice is off in demo mode. Tap a demo question below or type.", "retryable": False}]
