// Hook backing the chat page: sends one turn via postChat, turns SSE
// events into renderable per-message state (UC-08), remembers the last
// input for retry, and records each turn (UC-10) in session history.
import { useRouter } from "next/navigation";
import { Dispatch, SetStateAction, useState } from "react";
import { postChat } from "@/lib/api";
import { clearAuth } from "@/lib/auth";
import { COMPANY_DEFAULT, INITIAL_DEMO_MODE_GUESS } from "@/lib/config";
import { t } from "@/lib/i18n";
import { appendTurn, clearSession, getHistory, getSessionId } from "@/lib/session";
import { autoSpeak, cancel as cancelSpeech } from "@/lib/tts";
import type {
  ChatEvent,
  Entities,
  FollowupEvent,
  RefusalEvent,
  ResolvedEvent,
  RetrieveDebugMeta,
  StepEvent,
  WarningEvent,
} from "@/lib/types";

export type TranscriptMessage = {
  id: string;
  transcript: string;
  inputMode: "voice" | "text";
  entities?: Entities;
  retrieveMeta?: RetrieveDebugMeta;
  typing: "manual" | "web" | null;
  warning?: WarningEvent;
  step?: StepEvent;
  followup?: FollowupEvent;
  refusal?: RefusalEvent;
  resolved?: ResolvedEvent;
};
export type TurnError = { message: string; retryable: boolean };
type TurnInput = { audio?: Blob; text?: string };
type SetMessages = Dispatch<SetStateAction<TranscriptMessage[]>>;

function newMessage(id: string, transcript: string, inputMode: "voice" | "text", entities?: Entities): TranscriptMessage {
  return { id, transcript, inputMode, entities, typing: "manual" };
}

function patchMessage(messages: TranscriptMessage[], id: string, patch: Partial<TranscriptMessage>): TranscriptMessage[] {
  return messages.map((msg) => (msg.id === id ? { ...msg, ...patch } : msg));
}

/** Folds this turn's meta_update field(s) into the debug row and, once the
 * web fallback is known to have run, switches the typing indicator. */
function metaUpdatePatch(event: ChatEvent & { type: "meta_update" }): Partial<TranscriptMessage> {
  const patch: Partial<TranscriptMessage> = {};
  if (event.keywords != null) {
    patch.retrieveMeta = {
      keywords: event.keywords,
      filter_used: event.filter_used ?? "none",
      best_sim: event.best_sim ?? 0,
      rewrite_fallback: event.rewrite_fallback ?? false,
    };
  }
  if (event.web_used !== null && event.web_used !== undefined) patch.typing = "web";
  return patch;
}

type LanguageByMessageId = Record<string, string>;
type DemoEntryByMessageId = Record<string, string | null>;

/** Applies one SSE event to the message it belongs to; returns the
 * (possibly new) current message id for the rest of the turn. */
function applyEvent(
  event: ChatEvent, currentId: string | null, setMessages: SetMessages,
  languageById: LanguageByMessageId, demoEntryById: DemoEntryByMessageId, setDemoMode: (v: boolean) => void,
): string | null {
  if (event.type === "meta") {
    setDemoMode(event.demo_mode);
    appendTurn({ role: "technician", text: event.transcript });
    if (event.input_mode === "text" && currentId) {
      demoEntryById[currentId] = event.demo_entry_id;
      setMessages((m) => patchMessage(m, currentId!, { entities: event.entities }));
      return currentId;
    }
    const id = crypto.randomUUID();
    demoEntryById[id] = event.demo_entry_id;
    setMessages((m) => [...m, newMessage(id, event.transcript, "voice", event.entities)]);
    return id;
  }
  if (!currentId) return currentId;
  applyTurnEvent(event, currentId, setMessages, languageById, demoEntryById);
  return currentId;
}

/** Looks up the language carried by this turn's meta_update (UC-09), or the
 * `en` default fixed text is written in when none arrived yet. */
function turnLanguage(id: string, languageById: LanguageByMessageId): string {
  return languageById[id] ?? "en";
}

/** This turn's demo_entry_id (UC-16), stored on the assistant's history
 * turn so the next turn's `after` chaining can find it. */
function appendAssistantTurn(
  text: string, outcome: "step" | "followup" | "refusal" | "resolved", id: string, demoEntryById: DemoEntryByMessageId,
): void {
  appendTurn({ role: "assistant", text, outcome, demo_entry_id: demoEntryById[id] ?? null });
}

function applyTurnEvent(
  event: ChatEvent, id: string, setMessages: SetMessages, languageById: LanguageByMessageId, demoEntryById: DemoEntryByMessageId,
): void {
  if (event.type === "meta_update") {
    if (event.language) languageById[id] = event.language;
    setMessages((m) => patchMessage(m, id, metaUpdatePatch(event)));
  } else if (event.type === "safety") {
    setMessages((m) => patchMessage(m, id, { warning: event }));
  } else if (event.type === "step") {
    autoSpeak(event.text, event.language);
    appendAssistantTurn(event.text, "step", id, demoEntryById);
    setMessages((m) => patchMessage(m, id, { step: event, typing: null }));
  } else if (event.type === "followup") {
    autoSpeak(event.question, turnLanguage(id, languageById));
    appendAssistantTurn(event.question, "followup", id, demoEntryById);
    setMessages((m) => patchMessage(m, id, { followup: event, typing: null }));
  } else if (event.type === "refusal") {
    autoSpeak(event.text, turnLanguage(id, languageById));
    appendAssistantTurn(event.text, "refusal", id, demoEntryById);
    setMessages((m) => patchMessage(m, id, { refusal: event, typing: null }));
  } else if (event.type === "resolved") {
    autoSpeak(event.text, turnLanguage(id, languageById));
    appendAssistantTurn(event.text, "resolved", id, demoEntryById);
    setMessages((m) => patchMessage(m, id, { resolved: event, typing: null }));
  }
}

export function useChatTurn(company: string = COMPANY_DEFAULT) {
  const router = useRouter();
  const [messages, setMessages] = useState<TranscriptMessage[]>([]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<TurnError | null>(null);
  const [lastInput, setLastInput] = useState<TurnInput | null>(null);
  const [demoMode, setDemoMode] = useState(INITIAL_DEMO_MODE_GUESS);

  async function send(input: TurnInput) {
    cancelSpeech();
    setBusy(true);
    setError(null);
    setLastInput(input);
    const textId = input.text ? crypto.randomUUID() : null;
    if (textId) setMessages((m) => [...m, newMessage(textId, input.text!.trim(), "text")]);
    let currentId = textId;
    let endedCleanly = false;
    const languageById: LanguageByMessageId = {};
    const demoEntryById: DemoEntryByMessageId = {};

    try {
      for await (const event of postChat({ ...input, session_id: getSessionId(), company, history: getHistory() })) {
        currentId = applyEvent(event, currentId, setMessages, languageById, demoEntryById, setDemoMode);
        // An expired or revoked token should sign the technician out rather
        // than leave them retrying a toast that can never succeed.
        if (event.type === "error" && event.code === "UNAUTHORIZED") {
          clearAuth();
          router.replace("/login");
          return;
        }
        if (event.type === "error") setError({ message: event.message, retryable: event.retryable });
        if (event.type === "error" || event.type === "done") endedCleanly = true;
      }
      // Edge case: the stream closed without a done/error event (UC-08 edge case 1).
      if (!endedCleanly) setError({ message: t("chat.network.lost"), retryable: true });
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

  /** Clears the session, history and screen for a fresh problem (UC-10). */
  function reset() {
    cancelSpeech();
    clearSession();
    setMessages([]);
    setError(null);
    setLastInput(null);
  }

  return { messages, busy, error, send, retry, reset, notify, dismissError: () => setError(null), lastInput, demoMode };
}
