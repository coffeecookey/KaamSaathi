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

export type MetaEvent = {
  type: "meta";
  transcript: string;
  stt_language: string | null;
  input_mode: "voice" | "text";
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

export type ChatEvent = MetaEvent | ErrorEvent | DoneEvent;

/** Recorder lifecycle as surfaced to MicButton/page.tsx. */
export type RecorderState =
  | "idle"
  | "recording"
  | "transcribing"
  | "mic-denied"
  | "disabled";
