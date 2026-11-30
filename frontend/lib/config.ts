// Frontend copy of the backend's UC-01 constants (backend/app/config.py).
// Keep these two files in sync by hand.

export const NEXT_PUBLIC_API_URL =
  process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

// UC-16: best guess before the first backend response -- "live" only when
// the image was built with a GROQ_API_KEY (Appendix G); any other value
// (including unset, e.g. a frontend deployed separately) means demo. The
// backend's own `demo_mode` field on every response is authoritative.
export const INITIAL_DEMO_MODE_GUESS = process.env.NEXT_PUBLIC_KEYS_MODE !== "live";

export const AUDIO_MIME_ALLOWED = [
  "audio/webm;codecs=opus",
  "audio/webm",
  "audio/mp4",
  "audio/ogg",
];

export const MIC_MIN_DURATION_S = 0.5;
export const MIC_MAX_DURATION_S = 30;
export const AUDIO_MAX_BYTES = 5 * 1024 * 1024;

export const HISTORY_MAX_TURNS = 6;
export const HISTORY_MAX_CHARS = 4000;

export const TEXT_MAX_CHARS = 500;
export const TEXT_COUNTER_THRESHOLD = 400;

export const COMPANY_DEFAULT = "demo";

// Not named in UC-01; a safety-net abort so a stalled /chat request fails
// fast enough to show the network-drop toast instead of hanging forever.
export const CLIENT_CHAT_TIMEOUT_S = 30;

// UC-09 TTS values; stated in the use case prose rather than the Part 0
// table, kept here instead of inline per AGENTS.md's no-magic-numbers rule.
export const TTS_AUTO_PLAY_KEY = "ks_tts_auto";
export const TTS_RATE = 0.95;
export const TTS_PITCH = 1;
export const TTS_VOICE_WAIT_MS = 1000;

// --- UC-13: upload a manual PDF -----------------------------------------
export const PDF_MAX_BYTES = 20 * 1024 * 1024;
export const COMPANY_SLUG_PATTERN = /^[a-z0-9][a-z0-9_]{0,38}[a-z0-9]$/;
export const MODEL_NUMBER_PATTERN = /^[A-Za-z0-9-/]{3,20}$/;
export const MANUAL_NAME_MAX_CHARS = 80;
export const INGEST_CLIENT_TIMEOUT_S = 120;

// --- accounts: signup, login, onboarding, profile ------------------------
// Mirrors the "accounts" block in backend/app/config.py. Not in the spec;
// see login.md for why this feature extends it.
export const EMAIL_PATTERN = /^[^@\s]+@[^@\s.]+\.[^@\s]{2,}$/;
export const EMAIL_MAX_CHARS = 254;
export const PASSWORD_MIN_CHARS = 8;
export const PASSWORD_MAX_CHARS = 128;
export const NAME_MAX_CHARS = 60;
export const AGE_MIN = 16;
export const AGE_MAX = 80;
export const OTHER_LANGUAGES_MAX = 5;
export const AUTH_CLIENT_TIMEOUT_S = 15;

// localStorage, not sessionStorage: a login should survive closing a tab.
export const AUTH_TOKEN_KEY = "ks_auth_token";
export const AUTH_PROFILE_KEY = "ks_auth_profile";

// The seeded backend demo account, offered as one tap on the login page so a
// fresh clone with no .env still reaches the demo quickly (Appendix H.3).
export const DEMO_LOGIN_EMAIL = "demo@kaamsaathi.in";
export const DEMO_LOGIN_PASSWORD = "demo1234";
