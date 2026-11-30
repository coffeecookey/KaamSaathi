// Session store: keeps session_id and turns in sessionStorage.
// Trims history to HISTORY_MAX_TURNS / HISTORY_MAX_CHARS before each /chat call.
import { HISTORY_MAX_CHARS, HISTORY_MAX_TURNS } from "@/lib/config";
import type { HistoryTurn } from "@/lib/types";

const SESSION_ID_KEY = "kaamsaathi_session_id";
const HISTORY_KEY = "kaamsaathi_history";

/** Returns this tab's session_id, creating and persisting one if needed. */
export function getSessionId(): string {
  if (typeof window === "undefined") return "";
  const existing = window.sessionStorage.getItem(SESSION_ID_KEY);
  if (existing) return existing;
  const created = crypto.randomUUID();
  window.sessionStorage.setItem(SESSION_ID_KEY, created);
  return created;
}

/** Reads the stored history turns for this tab, oldest first. */
export function getHistory(): HistoryTurn[] {
  if (typeof window === "undefined") return [];
  const raw = window.sessionStorage.getItem(HISTORY_KEY);
  return raw ? (JSON.parse(raw) as HistoryTurn[]) : [];
}

/** Appends one turn, trims to the history limits, and persists the result. */
export function appendTurn(turn: HistoryTurn): HistoryTurn[] {
  const trimmed = trimHistory([...getHistory(), turn]);
  window.sessionStorage.setItem(HISTORY_KEY, JSON.stringify(trimmed));
  return trimmed;
}

/** Clears this tab's session_id and history (UC-10 "+ New problem"). */
export function clearSession(): void {
  if (typeof window === "undefined") return;
  window.sessionStorage.removeItem(SESSION_ID_KEY);
  window.sessionStorage.removeItem(HISTORY_KEY);
}

function trimHistory(turns: HistoryTurn[]): HistoryTurn[] {
  let kept = turns.slice(-HISTORY_MAX_TURNS);
  let totalChars = kept.reduce((sum, turn) => sum + turn.text.length, 0);
  while (totalChars > HISTORY_MAX_CHARS && kept.length > 0) {
    totalChars -= kept[0].text.length;
    kept = kept.slice(1);
  }
  return kept;
}
