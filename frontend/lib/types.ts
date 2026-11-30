// Mirrors backend/app/schemas.py. Keep the two in sync by hand.

export type TurnOutcome = "step" | "followup" | "refusal" | "resolved";

export type HistoryTurn = {
  role: "technician" | "assistant";
  text: string;
  outcome?: TurnOutcome;
  demo_entry_id?: string | null;
};

export type ChatRequest = {
  audio?: Blob;
  text?: string;
  session_id: string;
  company: string;
  history: HistoryTurn[];
};

export type Entities = {
  model: string | null;
  model_known: boolean;
  error_code: string | null;
  source: "turn" | "history" | "none";
  all_codes: string[];
};

export type MetaEvent = {
  type: "meta";
  turn_id: string;
  session_id: string;
  demo_mode: boolean;
  demo_fallback: boolean;
  demo_entry_id: string | null;
  input_mode: "voice" | "text";
  transcript: string;
  stt_language: string | null;
  entities: Entities;
  web_enabled: boolean;
};

export type FilterUsed = "model+code" | "code" | "model" | "unfiltered_fallback" | "none";

/** Debug signals merged from this turn's meta_update event(s); shown as a
 * dev-only collapsible row and nothing else. */
export type RetrieveDebugMeta = {
  keywords: string;
  filter_used: FilterUsed;
  best_sim: number;
  rewrite_fallback: boolean;
};

export type MetaUpdateEvent = {
  type: "meta_update";
  turn_id: string;
  keywords: string | null;
  rewrite_fallback: boolean | null;
  filter_used: FilterUsed | null;
  best_sim: number | null;
  web_used: boolean | null;
  web_error: string | null;
  language: string | null;
};

export type ManualSource = {
  type: "manual";
  manual_id: string | null;
  manual_name: string | null;
  page: number | null;
  section: string | null;
  chunk_id: string | null;
  quote: string;
  similarity: number | null;
};

export type WebSource = {
  type: "web";
  title: string | null;
  url: string | null;
  domain: string | null;
  quote: string | null;
};

export type StepSource = ManualSource | WebSource;

export type StepEvent = {
  type: "step";
  turn_id: string;
  index: number;
  text: string;
  language: string;
  safety_restricted: boolean;
  source: StepSource;
};

export type WarningEvent = {
  type: "safety";
  turn_id: string;
  text: string;
  keywords: string[];
};

export type FollowupEvent = {
  type: "followup";
  turn_id: string;
  question: string;
};

export type RefusalEvent = {
  type: "refusal";
  turn_id: string;
  reason: string;
  text: string;
  web_checked: boolean;
};

export type ResolvedEvent = {
  type: "resolved";
  turn_id: string;
  text: string;
};

export type ErrorEvent = {
  type: "error";
  turn_id: string;
  code: string;
  message: string;
  retryable: boolean;
};

export type DoneEvent = {
  type: "done";
  turn_id: string;
  demo_mode: boolean;
  steps_shown: number;
  dropped_steps: number;
  latency_ms: number;
};

export type ChatEvent =
  | MetaEvent
  | MetaUpdateEvent
  | WarningEvent
  | StepEvent
  | FollowupEvent
  | RefusalEvent
  | ResolvedEvent
  | ErrorEvent
  | DoneEvent;

/** Recorder lifecycle as surfaced to MicButton/page.tsx. */
export type RecorderState =
  | "idle"
  | "recording"
  | "transcribing"
  | "mic-denied"
  | "disabled";

// --- UC-13: upload a manual PDF ------------------------------------------

export type IngestResponse = {
  status: "indexed" | "duplicate";
  manual_id: string;
  manual_name: string;
  company: string;
  collection: string;
  pages: number;
  pages_indexed: number;
  chunks: number;
  models: string[];
  error_codes_found: string[];
  warnings: string[];
  took_ms: number;
  demo_mode: boolean;
};

// --- accounts: signup, login, onboarding, profile ------------------------

/** The Part 0 "Language tags": the languages a step can be written in. */
export type LangTag =
  | "hi"
  | "hi-Latn"
  | "en"
  | "bn"
  | "ta"
  | "te"
  | "mr"
  | "kn"
  | "ml"
  | "gu"
  | "pa"
  | "or"
  | "other";

export const LANG_TAGS: LangTag[] = [
  "hi",
  "hi-Latn",
  "en",
  "bn",
  "ta",
  "te",
  "mr",
  "kn",
  "ml",
  "gu",
  "pa",
  "or",
  "other",
];

export type Technician = {
  id: string;
  email: string;
  name: string | null;
  age: number | null;
  preferred_language: LangTag | null;
  other_languages: LangTag[];
  onboarded: boolean;
};

export type AuthResponse = {
  token: string;
  expires_at: string;
  technician: Technician;
  demo_mode: boolean;
};

export type Credentials = {
  email: string;
  password: string;
};

export type ProfileUpdateInput = {
  name: string;
  age: number;
  preferred_language: LangTag;
  other_languages: LangTag[];
};
