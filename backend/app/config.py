# App-wide constants and environment-derived flags. Every threshold, limit and
# model name used by the pipeline lives here so no other file hardcodes one.
import os
from pathlib import Path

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

# --- UC-03: entity extraction -------------------------------------------------
MODEL_FUZZY_MATCH_RATIO = 85  # rapidfuzz.fuzz.ratio cutoff for a "known" model
ERROR_CODE_TRIGGER_WINDOW_CHARS = 15  # how close a trigger word must be to a code
MODEL_TOKEN_MIN_LEN = 5
MODEL_TOKEN_MAX_LEN = 20

# --- UC-04: retrieve manual chunks --------------------------------------------
EMBEDDING_MODEL = "intfloat/multilingual-e5-small"
CHROMA_DIR = str(Path(__file__).resolve().parent.parent.parent / "data" / "chroma_db")
CHROMA_COLLECTION_PREFIX = "company_"
TOP_K = 5
MIN_CHUNK_SIM = 0.70
WEAK_SIM_THRESHOLD = 0.80

# Not named by the spec, which only says "the small Groq model"; picked for
# low latency since rewrite must stay under the 700ms p50 budget.
GROQ_REWRITE_MODEL = "llama-3.1-8b-instant"
REWRITE_TIMEOUT_S = 20
REWRITE_MAX_TOKENS = 60
REWRITE_TEMPERATURE = 0
REWRITE_HISTORY_TURNS = 2  # last 2 turns feed the rewrite prompt
REWRITE_MAX_KEYWORDS = 25  # keywords longer than this fall back to the raw text

# --- UC-05: web search fallback -----------------------------------------------
TAVILY_API_KEY = os.getenv("TAVILY_API_KEY", "")
WEB_ENABLED = bool(TAVILY_API_KEY)
WEB_MAX_RESULTS = 3
WEB_SEARCH_TIMEOUT_S = 6
WEB_QUERY_MAX_CHARS = 400
WEB_CONTENT_MIN_CHARS = 80
WEB_CONTENT_MAX_CHARS = 1500
