// Hook backing the chat page: sends one turn via postChat, turns SSE
// events into renderable state, and remembers the last input for retry.
import { useState } from "react";
import { postChat } from "@/lib/api";
import { COMPANY_DEFAULT } from "@/lib/config";
import { t } from "@/lib/i18n";
import { appendTurn, getHistory, getSessionId } from "@/lib/session";
import type { Entities, RetrieveMeta } from "@/lib/types";

export type TranscriptMessage = {
  id: string;
  transcript: string;
  inputMode: "voice" | "text";
  entities?: Entities;
  retrieveMeta?: RetrieveMeta;
};
export type TurnError = { message: string; retryable: boolean };
type TurnInput = { audio?: Blob; text?: string };

export function useChatTurn() {
  const [messages, setMessages] = useState<TranscriptMessage[]>([]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<TurnError | null>(null);
  const [lastInput, setLastInput] = useState<TurnInput | null>(null);

  async function send(input: TurnInput) {
    setBusy(true);
    setError(null);
    setLastInput(input);
    // Typed text is known up front, so it renders instantly; a voice turn's
    // transcript isn't known until the `meta` event comes back from STT.
    // Either way, entities arrive on `meta` and are attached once there.
    const textMessageId = input.text ? crypto.randomUUID() : null;
    let currentMessageId = textMessageId;
    if (textMessageId) {
      setMessages((m) => [...m, { id: textMessageId, transcript: input.text!.trim(), inputMode: "text" }]);
    }
    try {
      for await (const event of postChat({ ...input, session_id: getSessionId(), company: COMPANY_DEFAULT, history: getHistory() })) {
        if (event.type === "meta") {
          appendTurn({ role: "technician", text: event.transcript });
          if (event.input_mode === "voice") {
            currentMessageId = crypto.randomUUID();
            setMessages((m) => [
              ...m,
              { id: currentMessageId!, transcript: event.transcript, inputMode: "voice", entities: event.entities },
            ]);
          } else if (currentMessageId) {
            setMessages((m) => m.map((msg) => (msg.id === currentMessageId ? { ...msg, entities: event.entities } : msg)));
          }
        } else if (event.type === "step" && currentMessageId) {
          setMessages((m) => m.map((msg) => (msg.id === currentMessageId ? { ...msg, retrieveMeta: event.meta } : msg)));
        } else if (event.type === "error") {
          setError({ message: event.message, retryable: event.retryable });
        }
      }
    } catch {
      setError({ message: t("error.NETWORK"), retryable: true });
    } finally {
      setBusy(false);
    }
  }

  function notify(message: string) {
    setError({ message, retryable: false });
  }

  function retry() {
    if (lastInput) void send(lastInput);
  }

  return { messages, busy, error, send, retry, notify, dismissError: () => setError(null), lastInput };
}
