// Shared submit state for the account forms: tracks the in-flight flag and
// turns a thrown AuthError into a message the form can show.
"use client";

import { useState } from "react";
import { AuthError } from "@/lib/api";
import { t } from "@/lib/i18n";

export type AuthForm = {
  submitting: boolean;
  errorMessage: string;
  submit: (action: () => Promise<void>) => Promise<void>;
};

/** Runs one form submission, holding `submitting` until it fails. On success
 * the caller navigates away, so the flag is deliberately left set. */
export function useAuthForm(): AuthForm {
  const [submitting, setSubmitting] = useState(false);
  const [errorMessage, setErrorMessage] = useState("");

  async function submit(action: () => Promise<void>): Promise<void> {
    if (submitting) return;
    setSubmitting(true);
    setErrorMessage("");
    try {
      await action();
    } catch (error) {
      setErrorMessage(error instanceof AuthError ? error.message : t("chat.network.lost"));
      setSubmitting(false);
    }
  }

  return { submitting, errorMessage, submit };
}
