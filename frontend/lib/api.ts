// Backend API client: postChat posts one turn as multipart/form-data and
// yields SSE events as they arrive (UC-01/02); postIngest uploads a manual
// PDF to /ingest (UC-13); the /auth calls sign a technician in and out.
// All throw on network failure so callers can retry.
import { getToken } from "@/lib/auth";
import {
  AUTH_CLIENT_TIMEOUT_S,
  CLIENT_CHAT_TIMEOUT_S,
  INGEST_CLIENT_TIMEOUT_S,
  NEXT_PUBLIC_API_URL,
} from "@/lib/config";
import { parseSseStream } from "@/lib/sse";
import type {
  AuthResponse,
  ChatEvent,
  Credentials,
  HistoryTurn,
  IngestResponse,
  ProfileUpdateInput,
  Technician,
} from "@/lib/types";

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
    headers: authHeaders(),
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

// --- accounts: signup, login, onboarding, profile ------------------------

export class AuthError extends Error {
  code: string;
  constructor(code: string, message: string) {
    super(message);
    this.code = code;
  }
}

/** Register a technician and sign them in. They are not onboarded yet. */
export async function postSignup(body: Credentials): Promise<AuthResponse> {
  return authFetch<AuthResponse>("/auth/signup", "POST", body);
}

/** Sign in an existing technician. */
export async function postLogin(body: Credentials): Promise<AuthResponse> {
  return authFetch<AuthResponse>("/auth/login", "POST", body);
}

/** Revoke the current session server-side. Safe to call with a stale token. */
export async function postLogout(): Promise<void> {
  await authFetch<{ ok: boolean }>("/auth/logout", "POST");
}

/** Re-read the signed-in technician's profile from the server. */
export async function getMe(): Promise<Technician> {
  return authFetch<Technician>("/auth/me", "GET");
}

/** Save the onboarding answers and mark the technician onboarded. */
export async function putMe(body: ProfileUpdateInput): Promise<Technician> {
  return authFetch<Technician>("/auth/me", "PUT", body);
}

/** The Authorization header for the stored token, or {} when signed out. */
function authHeaders(): Record<string, string> {
  const token = getToken();
  return token ? { Authorization: `Bearer ${token}` } : {};
}

/** One JSON call to an /auth route, unwrapping the A.5 error body on failure. */
async function authFetch<T>(path: string, method: string, body?: unknown): Promise<T> {
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), AUTH_CLIENT_TIMEOUT_S * 1000);
  const response = await fetch(`${NEXT_PUBLIC_API_URL}${path}`, {
    method,
    headers: { "Content-Type": "application/json", ...authHeaders() },
    body: body === undefined ? undefined : JSON.stringify(body),
    signal: controller.signal,
  }).finally(() => clearTimeout(timer));

  const parsed = await response.json();
  if (!response.ok) throw new AuthError(parsed.error?.code ?? "INTERNAL", parsed.error?.message ?? "");
  return parsed as T;
}
