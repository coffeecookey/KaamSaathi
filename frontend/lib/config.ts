// Frontend copy of the backend's UC-01 constants (backend/app/config.py).
// Keep these two files in sync by hand.

export const NEXT_PUBLIC_API_URL =
  process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

export const DEMO_MODE = process.env.NEXT_PUBLIC_DEMO_MODE === "true";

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
