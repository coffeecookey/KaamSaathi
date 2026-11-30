// Backend API client: postChat posts one turn as multipart/form-data and
// yields SSE events as they arrive (UC-01/02); postIngest uploads a manual
// PDF to /ingest (UC-13). Both throw on network failure so callers can retry.
import { CLIENT_CHAT_TIMEOUT_S, INGEST_CLIENT_TIMEOUT_S, NEXT_PUBLIC_API_URL } from "@/lib/config";
import { parseSseStream } from "@/lib/sse";
import type { ChatEvent, HistoryTurn, IngestResponse } from "@/lib/types";

export type PostChatInput = {
  audio?: Blob;
  text?: string;
  session_id: string;
  company: string;
  history: HistoryTurn[];
};

function buildForm(input: PostChatInput): FormData {
  const form = new FormData();
  form.set("session_id", input.session_id);
  form.set("company", input.company);
  form.set("history", JSON.stringify(input.history));
  if (input.text) form.set("text", input.text);
  if (input.audio) form.set("audio", input.audio, "clip.webm");
  return form;
}

/** Send one chat turn and yield SSE events as they arrive. Aborts after
 * CLIENT_CHAT_TIMEOUT_S if the server never responds. */
export async function* postChat(input: PostChatInput): AsyncGenerator<ChatEvent> {
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), CLIENT_CHAT_TIMEOUT_S * 1000);
  const response = await fetch(`${NEXT_PUBLIC_API_URL}/chat`, {
    method: "POST",
    body: buildForm(input),
    signal: controller.signal,
  }).finally(() => clearTimeout(timer));

  if (!response.ok) {
    const body = await response.json();
    yield { type: "error", turn_id: "", code: body.error.code, message: body.error.message, retryable: body.error.retryable };
    return;
  }
  yield* parseSseStream(response);
}

/** Upload a manual PDF to /ingest (UC-13) and return its parsed JSON result
 * (either the A.6 success body or, on failure, the thrown error's A.5 body). */
export async function postIngest(form: FormData): Promise<IngestResponse> {
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), INGEST_CLIENT_TIMEOUT_S * 1000);
  const response = await fetch(`${NEXT_PUBLIC_API_URL}/ingest`, {
    method: "POST",
    body: form,
    signal: controller.signal,
  }).finally(() => clearTimeout(timer));
  const body = await response.json();
  if (!response.ok) throw new IngestError(body.error.code, body.error.message);
  return body as IngestResponse;
}

export class IngestError extends Error {
  code: string;
  constructor(code: string, message: string) {
    super(message);
    this.code = code;
  }
}
