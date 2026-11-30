// Parses a fetch Response's text/event-stream body into ChatEvent objects:
// splits on blank lines, ignores `:` comments (the UC-08 heartbeat), and
// skips a malformed event's JSON rather than failing the whole stream.
import type { ChatEvent } from "@/lib/types";

/** Reads `response.body` as Server-Sent Events, yielding one ChatEvent per
 * `data:` line as chunks arrive. */
export async function* parseSseStream(response: Response): AsyncGenerator<ChatEvent> {
  const reader = response.body!.getReader();
  const decoder = new TextDecoder();
  let buffer = "";
  for (;;) {
    const { done, value } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });
    const lastBoundary = buffer.lastIndexOf("\n\n");
    if (lastBoundary === -1) continue;
    yield* parseBlocks(buffer.slice(0, lastBoundary));
    buffer = buffer.slice(lastBoundary + 2);
  }
}

function* parseBlocks(text: string): Generator<ChatEvent> {
  for (const block of text.split("\n\n")) {
    const event = parseBlock(block);
    if (event) yield event;
  }
}

/** Parses one SSE block into a ChatEvent, or null for a heartbeat comment
 * or a malformed event (logged and skipped, never thrown). */
function parseBlock(block: string): ChatEvent | null {
  if (!block.trim() || block.startsWith(":")) return null;
  const dataLine = block.split("\n").find((line) => line.startsWith("data: "));
  if (!dataLine) return null;
  try {
    return JSON.parse(dataLine.slice("data: ".length)) as ChatEvent;
  } catch {
    console.warn("Skipping malformed SSE event", block);
    return null;
  }
}
