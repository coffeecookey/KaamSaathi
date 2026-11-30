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

# The spec's named model (llama-3.1-8b-instant) is no longer served on this
# Groq account (404 model_not_found) -- swapped for the fastest available
# general-purpose model. Can still be overridden via env.
GROQ_REWRITE_MODEL = os.getenv("GROQ_REWRITE_MODEL") or "openai/gpt-oss-20b"
REWRITE_TIMEOUT_S = 20
# gpt-oss models spend tokens on hidden reasoning before the JSON answer;
# 60 (enough for llama-3.1-8b-instant) truncated every reply.
REWRITE_MAX_TOKENS = 300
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

# The spec's named model (llama-3.3-70b-versatile) is no longer served on
# this Groq account either; swapped for the largest available general-
# purpose model, for the best instruction-following on the JSON schema.
GROQ_DRAFT_MODEL = os.getenv("GROQ_DRAFT_MODEL") or "openai/gpt-oss-120b"
DRAFT_TIMEOUT_S = 20
DRAFT_MAX_TOKENS = 1500  # gpt-oss's hidden reasoning tokens need more room than 700
# 0, not the spec's unlisted 0.2: a troubleshooting assistant should answer
# the same grounded way every time, not sample creatively between a step
# and a follow-up for the same weak-retrieval question.
DRAFT_TEMPERATURE = 0
DRAFT_RATE_LIMIT_RETRY_WAIT_S = 3  # retries once after min(retry-after, this)
DRAFT_RATE_LIMIT_MESSAGE_WAIT_S = 10  # what we tell the user to wait
MAX_DRAFT_CANDIDATES = 3
MAX_STEPS_PER_TURN = 1

QUOTE_MIN_CHARS = 20
QUOTE_MAX_CHARS = 250
QUOTE_MIN_WORDS = 4
QUOTE_FUZZY_MIN_RATIO = 90  # rapidfuzz.fuzz.partial_ratio cutoff for a verified quote

# --- UC-07: safety layer -------------------------------------------------------
SAFETY_KEYWORDS_PATH = str(Path(__file__).resolve().parent.parent.parent / "data" / "safety_keywords.json")

# --- UC-11: follow-up question -------------------------------------------------
FOLLOWUP_QUESTION_MAX_CHARS = 150

# --- UC-08: stream the step with its source -----------------------------------
SSE_HEARTBEAT_S = 10  # ": ping" comment written after this long with no event
DRAFT_STEP_MAX_CHARS = 300  # longer step text is cut at the last sentence boundary

# --- UC-13/14: upload, parse, chunk, tag and index a manual -------------------
PDF_MAX_BYTES = 20 * 1024 * 1024  # 20 MB
PDF_MAX_PAGES = 400
MIN_TEXT_CHARS_PER_PAGE = 50  # pages with less extracted text count as image-only
SCANNED_PAGE_RATIO = 0.8  # >= this fraction of image-only pages rejects the PDF
MODEL_NUMBER_PATTERN = r"^[A-Za-z0-9\-/]{3,20}$"
MAX_MODELS_PER_MANUAL = 30
MANUAL_NAME_MAX_CHARS = 80
AC_TERMS = [
    "air conditioner", "split", "inverter", "compressor", "refrigerant",
    "indoor unit", "outdoor unit", "cooling", "btu", "tonnage", "evaporator", "condenser",
]
AC_TERMS_MIN_DISTINCT = 3  # fewer distinct terms found -> NOT_AC_MANUAL
CHUNK_CHARS = 900
CHUNK_OVERLAP = 150
CHUNK_MIN_MERGE_CHARS = 40  # a chunk shorter than this is merged into the previous one
METADATA_MODEL_SCAN_PAGES = 3  # the model-number regex only scans the first N pages
EMBED_PASSAGE_BATCH = 32
UPSERT_BATCH = 256
BUILD_INFO_PATH = str(Path(__file__).resolve().parent.parent.parent / "data" / "chroma_db" / "BUILD_INFO.json")

# --- UC-15: check whether a claim is in the manual -----------------------------
CLAIM_MIN_CHARS = 10
CLAIM_MAX_CHARS = 500
CHECK_MANUAL_CANDIDATES = 3

# --- accounts: signup, login, onboarding, profile -----------------------------
# Not in the spec: the spec has no auth (it says "exactly three routes" and
# "the backend is stateless"). See login.md for the deviations. SUPPORTED_LANGUAGES
# is the one exception -- it codifies the Part 0 "Language tags" list.
USERS_DB_PATH = str(Path(__file__).resolve().parent.parent.parent / "data" / "users.db")
EMAIL_MAX_CHARS = 254  # RFC 5321 practical maximum
EMAIL_PATTERN = r"^[^@\s]+@[^@\s.]+\.[^@\s]{2,}$"
PASSWORD_MIN_CHARS = 8
PASSWORD_MAX_CHARS = 128  # bounds the PBKDF2 work a caller can force on the server
PBKDF2_ITERATIONS = 200_000
PBKDF2_SALT_BYTES = 16
SESSION_TOKEN_BYTES = 32  # 256 bits of secrets.token_urlsafe entropy
SESSION_TTL_DAYS = 30
NAME_MAX_CHARS = 60
AGE_MIN = 16
AGE_MAX = 80
OTHER_LANGUAGES_MAX = 5
SUPPORTED_LANGUAGES = ["hi", "hi-Latn", "en", "bn", "ta", "te", "mr", "kn", "ml", "gu", "pa", "or", "other"]
# Seeded at startup so a judge can reach the demo with no signup (Appendix H.3 item 1).
DEMO_TECHNICIAN_EMAIL = "demo@kaamsaathi.in"
DEMO_TECHNICIAN_PASSWORD = "demo1234"
DEMO_TECHNICIAN_NAME = "Demo Technician"
DEMO_TECHNICIAN_LANGUAGE = "hi-Latn"

# --- UC-16: DEMO_MODE without GROQ_API_KEY -------------------------------------
DEMO_CACHE_PATH = str(Path(__file__).resolve().parent.parent.parent / "data" / "demo_cache.json")
DEMO_MATCH_MIN = 85  # rapidfuzz token_set_ratio needed to replay a cached answer
DEMO_MIN_SHARED_WORDS = 3  # typed text and a cached phrase must share this many words
DEMO_STEP_DELAY_S = 0.25  # pause before the first step/followup/refusal/resolved event
