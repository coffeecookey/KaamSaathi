# UC-02 (ask by typed text): /chat validation and SSE events for the
# text-only path. No audio, no network; the fake_groq fixture is unused.
from app import config
from tests.conftest import read_sse

FORM = {"session_id": "11111111-1111-4111-8111-111111111111", "company": "demo", "history": "[]"}


def test_text_only_turn_skips_stt_and_echoes_trimmed_text(client):
    response = client.post("/chat", data={**FORM, "text": "  AC mein E4 error hai  "})
    events = read_sse(response.text)
    meta = events[0]
    assert meta["event"] == "meta"
    assert meta["turn_id"]
    assert meta["session_id"] == FORM["session_id"]
    assert meta["demo_mode"] is False
    assert meta["transcript"] == "AC mein E4 error hai"
    assert meta["stt_language"] is None
    assert meta["input_mode"] == "text"
    assert meta["entities"] == {
        "model": None, "model_known": False, "error_code": "E4",
        "source": "turn", "all_codes": ["E4"],
    }


def test_devanagari_text_is_passed_through_unchanged(client):
    response = client.post("/chat", data={**FORM, "text": "एसी में ई4 एरर"})
    events = read_sse(response.text)
    assert events[0]["transcript"] == "एसी में ई4 एरर"
    assert events[0]["entities"]["error_code"] == "E4"


def test_whitespace_only_text_returns_empty_input(client):
    response = client.post("/chat", data={**FORM, "text": "   "})
    assert response.status_code == 400
    assert response.json()["error"]["code"] == "EMPTY_INPUT"


def test_emoji_only_text_returns_empty_input(client):
    response = client.post("/chat", data={**FORM, "text": "🙏"})
    assert response.status_code == 400
    assert response.json()["error"]["code"] == "EMPTY_INPUT"


def test_punctuation_only_text_returns_empty_input(client):
    response = client.post("/chat", data={**FORM, "text": "??"})
    assert response.status_code == 400
    assert response.json()["error"]["code"] == "EMPTY_INPUT"


def test_text_over_500_chars_returns_text_too_long(client):
    response = client.post("/chat", data={**FORM, "text": "a" * (config.TEXT_MAX_CHARS + 1)})
    assert response.status_code == 400
    body = response.json()
    assert body["error"]["code"] == "TEXT_TOO_LONG"
    assert body["error"]["message"] == "Keep your question under 500 characters."


def test_text_at_exactly_500_chars_is_accepted(client):
    response = client.post("/chat", data={**FORM, "text": "a" * config.TEXT_MAX_CHARS})
    assert response.status_code == 200


def test_both_audio_and_text_returns_ambiguous_input(client):
    files = {"audio": ("clip.webm", b"fake-audio-bytes", "audio/webm")}
    response = client.post("/chat", data={**FORM, "text": "E4 error"}, files=files)
    assert response.status_code == 400
    body = response.json()
    assert body["error"]["code"] == "AMBIGUOUS_INPUT"
    assert body["error"]["message"] == "Either speak or type, not both."


def test_audio_with_blank_text_is_not_ambiguous(client, fake_groq):
    files = {"audio": ("clip.webm", b"fake-audio-bytes", "audio/webm")}
    response = client.post("/chat", data={**FORM, "text": "   "}, files=files)
    assert response.status_code == 200
