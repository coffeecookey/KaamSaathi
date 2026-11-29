# App-wide constants and environment-derived flags. Every threshold, limit and
# model name used by the pipeline lives here so no other file hardcodes one.
import os

GROQ_API_KEY = os.getenv("GROQ_API_KEY", "")

# No keys at all -> app still boots and serves canned/degraded behaviour.
DEMO_MODE = os.getenv("DEMO_MODE", "").lower() == "true" or not GROQ_API_KEY

NEXT_PUBLIC_API_URL = os.getenv("NEXT_PUBLIC_API_URL", "http://localhost:8000")

# --- UC-01: voice input -----------------------------------------------------
AUDIO_MIME_ALLOWED = {
    "audio/webm",
    "audio/webm;codecs=opus",
    "audio/mp4",
    "audio/ogg",
}
AUDIO_MAX_BYTES = 5 * 1024 * 1024  # 5 MB
AUDIO_MIN_DURATION_S = 0.5
AUDIO_MAX_DURATION_S = 30

STT_MODEL = "whisper-large-v3"
STT_TIMEOUT_S = 15
STT_PROMPT = (
    "AC repair. Error codes like E4, E1, F0, H6, CH05. "
    "Compressor, PCB, capacitor, gas, indoor unit, outdoor unit."
)
STT_NO_SPEECH_PROB_THRESHOLD = 0.6
STT_RATE_LIMIT_RETRY_WAIT_S = 3  # retries once after min(retry-after, this)
STT_RATE_LIMIT_MESSAGE_WAIT_S = 10  # what we tell the user to wait

HALLUCINATION_PHRASES = [
    "thank you for watching",
    "thanks for watching",
    "subtitles by",
    "subscribe to my channel",
    "dhanyavaad",
    "धन्यवाद",
]

# --- UC-02: typed text input -------------------------------------------------
TEXT_MAX_CHARS = 500
TEXT_COUNTER_THRESHOLD = 400  # show a remaining-chars counter past this length

# --- session / history -------------------------------------------------------
COMPANY_SLUG_REGEX = r"^[a-z0-9][a-z0-9_]{0,38}[a-z0-9]$"
COMPANY_DEFAULT = "demo"
HISTORY_MAX_TURNS = 6
HISTORY_MAX_CHARS = 4000
