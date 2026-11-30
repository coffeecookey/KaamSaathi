// Mirrors backend/app/schemas.py. Keep the two in sync by hand.

export type HistoryTurn = {
  role: "technician" | "assistant";
  text: string;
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
  where: Record<string, unknown> | null;
  all_codes: string[];
};

export type MetaEvent = {
  type: "meta";
  transcript: string;
  stt_language: string | null;
  input_mode: "voice" | "text";
  entities: Entities;
};

export type FilterUsed = "model+code" | "code" | "model" | "unfiltered_fallback" | "none";

export type RetrieveMeta = {
  keywords: string;
  filter_used: FilterUsed;
  best_sim: number;
  rewrite_fallback: boolean;
};

export type StepEvent = {
  type: "step";
  step: "retrieve";
  meta: RetrieveMeta;
};

export type MetaUpdateEvent = {
  type: "meta_update";
  web_used: boolean;
  web_error: string | null;
};

export type ErrorEvent = {
  type: "error";
  code: string;
  message: string;
  retryable: boolean;
};

export type DoneEvent = {
  type: "done";
};

export type ChatEvent = MetaEvent | StepEvent | MetaUpdateEvent | ErrorEvent | DoneEvent;

/** Recorder lifecycle as surfaced to MicButton/page.tsx. */
export type RecorderState =
  | "idle"
  | "recording"
  | "transcribing"
  | "mic-denied"
  | "disabled";
