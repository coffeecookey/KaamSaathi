// Auth store: keeps the session token and the cached technician profile in
// localStorage, so a login survives closing the tab. Separate from
// lib/session.ts, which owns the *conversation* session.
import { AUTH_PROFILE_KEY, AUTH_TOKEN_KEY } from "@/lib/config";
import type { Technician } from "@/lib/types";

/** The current session token, or null when nobody is signed in. */
export function getToken(): string | null {
  if (typeof window === "undefined") return null;
  return window.localStorage.getItem(AUTH_TOKEN_KEY);
}

/** The cached profile of the signed-in technician, or null if absent/corrupt. */
export function getProfile(): Technician | null {
  if (typeof window === "undefined") return null;
  const raw = window.localStorage.getItem(AUTH_PROFILE_KEY);
  if (!raw) return null;
  try {
    return JSON.parse(raw) as Technician;
  } catch {
    return null;
  }
}

/** Stores the token and profile returned by signup or login. */
export function saveAuth(token: string, technician: Technician): void {
  window.localStorage.setItem(AUTH_TOKEN_KEY, token);
  saveProfile(technician);
}

/** Replaces the cached profile, e.g. after onboarding saves new answers. */
export function saveProfile(technician: Technician): void {
  window.localStorage.setItem(AUTH_PROFILE_KEY, JSON.stringify(technician));
}

/** Forgets the token and profile. Callers also clear the chat session. */
export function clearAuth(): void {
  if (typeof window === "undefined") return;
  window.localStorage.removeItem(AUTH_TOKEN_KEY);
  window.localStorage.removeItem(AUTH_PROFILE_KEY);
}
