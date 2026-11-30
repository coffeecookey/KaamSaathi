// Signs the technician out: revokes the session, clears the stored token and
// the chat history, and returns to /login.
"use client";

import { t } from "@/lib/i18n";

/** Pill button that calls the caller's logout handler. */
export default function LogoutButton({ onLogout }: { onLogout: () => void }) {
  return (
    <button type="button" className="new-problem-button" onClick={onLogout}>
      {t("auth.logout.button")}
    </button>
  );
}
