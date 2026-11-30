// Route guard for the signed-in pages: sends a visitor with no token to
// /login and a technician who hasn't finished onboarding to /onboarding.
// Also owns logout, which clears both the auth and the chat session.
"use client";

import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { postLogout } from "@/lib/api";
import { clearAuth, getProfile, getToken } from "@/lib/auth";
import { clearSession } from "@/lib/session";
import type { Technician } from "@/lib/types";

export type AuthGuard = {
  profile: Technician | null;
  ready: boolean;
  logout: () => Promise<void>;
};

/** Guards a page behind a signed-in, onboarded technician. `ready` stays
 * false until the check passes, so callers can render nothing until then.
 * Pass `requireOnboarded: false` on the onboarding page itself. */
export function useAuthGuard(requireOnboarded = true): AuthGuard {
  const router = useRouter();
  const [profile, setProfile] = useState<Technician | null>(null);
  const [ready, setReady] = useState(false);

  // localStorage is only readable after mount; reading during render would
  // make the server and client markup disagree (see TtsToggle).
  useEffect(() => {
    if (!getToken()) {
      router.replace("/login");
      return;
    }
    const stored = getProfile();
    if (requireOnboarded && !stored?.onboarded) {
      router.replace("/onboarding");
      return;
    }
    setProfile(stored);
    setReady(true);
  }, [router, requireOnboarded]);

  async function logout(): Promise<void> {
    // Revoke server-side first, but never block the client from signing out.
    await postLogout().catch(() => undefined);
    clearAuth();
    clearSession();
    router.replace("/login");
  }

  return { profile, ready, logout };
}
