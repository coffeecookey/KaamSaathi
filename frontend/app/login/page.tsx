// Login screen: email + password, plus a one-tap demo account so a fresh
// clone with no .env still reaches the chat quickly (Appendix H.3 item 1).
"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";
import AuthField from "@/components/AuthField";
import AuthSubmit from "@/components/AuthSubmit";
import { postLogin } from "@/lib/api";
import { saveAuth } from "@/lib/auth";
import { DEMO_LOGIN_EMAIL, DEMO_LOGIN_PASSWORD, EMAIL_MAX_CHARS, PASSWORD_MAX_CHARS } from "@/lib/config";
import { t } from "@/lib/i18n";
import type { Credentials } from "@/lib/types";
import { useAuthForm } from "@/lib/useAuthForm";

export default function LoginPage() {
  const router = useRouter();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const { submitting, errorMessage, submit } = useAuthForm();

  function handleSubmit() {
    void submit(async () => {
      const result = await postLogin({ email: email.trim(), password });
      saveAuth(result.token, result.technician);
      router.replace(result.technician.onboarded ? "/" : "/onboarding");
    });
  }

  return (
    <main className="auth-page">
      <h1>{t("auth.login.heading")}</h1>
      <p className="auth-page__subtitle">{t("auth.login.subtitle")}</p>
      <LoginFields
        email={email} setEmail={setEmail} password={password}
        setPassword={setPassword} onEnter={handleSubmit}
      />
      <AuthSubmit
        label={t("auth.login.submit")} busyLabel={t("auth.login.submitting")}
        busy={submitting} disabled={!email.trim() || !password}
        errorMessage={errorMessage} onClick={handleSubmit}
      />
      <DemoAccountButton onPick={(credentials) => {
        setEmail(credentials.email);
        setPassword(credentials.password);
      }} />
      <p className="auth-page__switch">
        {t("auth.login.noAccount")} <Link href="/signup">{t("auth.login.signupLink")}</Link>
      </p>
    </main>
  );
}

/** Fills the form with the seeded demo credentials (Appendix H.3 item 1). */
function DemoAccountButton({ onPick }: { onPick: (credentials: Credentials) => void }) {
  return (
    <button
      type="button"
      className="new-problem-button auth-page__demo"
      onClick={() => onPick({ email: DEMO_LOGIN_EMAIL, password: DEMO_LOGIN_PASSWORD })}
    >
      {t("auth.login.useDemo")}
    </button>
  );
}

type FieldProps = {
  email: string; setEmail: (v: string) => void;
  password: string; setPassword: (v: string) => void;
  onEnter: () => void;
};

/** The email and password inputs. */
function LoginFields({ email, setEmail, password, setPassword, onEnter }: FieldProps) {
  return (
    <div className="upload-form">
      <AuthField
        label={t("auth.field.email")} value={email} onChange={setEmail}
        type="email" autoComplete="email" maxLength={EMAIL_MAX_CHARS} onEnter={onEnter}
      />
      <AuthField
        label={t("auth.field.password")} value={password} onChange={setPassword}
        type="password" autoComplete="current-password" maxLength={PASSWORD_MAX_CHARS} onEnter={onEnter}
      />
    </div>
  );
}
