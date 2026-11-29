// Chat API client: posts one turn as multipart/form-data and yields SSE
// events as they arrive. Throws on network failure so callers can retry.
import { CLIENT_CHAT_TIMEOUT_S, NEXT_PUBLIC_API_URL } from "@/lib/config";
import type { ChatEvent, HistoryTurn } from "@/lib/types";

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

function parseEvents(block: string): ChatEvent[] {
  return block
    .split("\n\n")
    .filter((chunk) => chunk.trim().length > 0)
    .map((chunk) => {
      const dataLine = chunk.split("\n").find((line) => line.startsWith("data: "));
      return JSON.parse(dataLine!.slice("data: ".length)) as ChatEvent;
    });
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
    yield { type: "error", code: body.code, message: body.message, retryable: false };
    return;
  }
  for await (const event of readEventStream(response)) {
    yield event;
  }
}

async function* readEventStream(response: Response): AsyncGenerator<ChatEvent> {
  const reader = response.body!.getReader();
  const decoder = new TextDecoder();
  let buffer = "";
  for (;;) {
    const { done, value } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });
    const lastBoundary = buffer.lastIndexOf("\n\n");
    if (lastBoundary === -1) continue;
    for (const event of parseEvents(buffer.slice(0, lastBoundary))) {
      yield event;
    }
    buffer = buffer.slice(lastBoundary + 2);
  }
}
