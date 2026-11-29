// Hook backing the chat page: sends one turn via postChat, turns SSE
// events into renderable state, and remembers the last input for retry.
import { useState } from "react";
import { postChat } from "@/lib/api";
import { COMPANY_DEFAULT } from "@/lib/config";
import { t } from "@/lib/i18n";
import { appendTurn, getHistory, getSessionId } from "@/lib/session";

export type TranscriptMessage = { id: string; transcript: string; inputMode: "voice" | "text" };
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
    if (input.text) {
      setMessages((m) => [...m, { id: crypto.randomUUID(), transcript: input.text!.trim(), inputMode: "text" }]);
    }
    try {
      for await (const event of postChat({ ...input, session_id: getSessionId(), company: COMPANY_DEFAULT, history: getHistory() })) {
        if (event.type === "meta") {
          appendTurn({ role: "technician", text: event.transcript });
          if (event.input_mode === "voice") {
            setMessages((m) => [...m, { id: crypto.randomUUID(), transcript: event.transcript, inputMode: "voice" }]);
          }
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
