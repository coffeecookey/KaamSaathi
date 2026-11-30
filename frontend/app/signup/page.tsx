// Signup screen: email, password and confirmation. On success the technician
// is signed in already and goes straight to onboarding.
"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";
import AuthField from "@/components/AuthField";
import AuthSubmit from "@/components/AuthSubmit";
import { postSignup } from "@/lib/api";
import { saveAuth } from "@/lib/auth";
import { EMAIL_MAX_CHARS, EMAIL_PATTERN, PASSWORD_MAX_CHARS, PASSWORD_MIN_CHARS } from "@/lib/config";
import { t } from "@/lib/i18n";
import { useAuthForm } from "@/lib/useAuthForm";

export default function SignupPage() {
  const router = useRouter();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [confirm, setConfirm] = useState("");
  const { submitting, errorMessage, submit } = useAuthForm();
  const errors = fieldErrors(email, password, confirm);

  function handleSubmit() {
    void submit(async () => {
      const result = await postSignup({ email: email.trim(), password });
      saveAuth(result.token, result.technician);
      router.replace("/onboarding");
    });
  }

  return (
    <main className="auth-page">
      <h1>{t("auth.signup.heading")}</h1>
      <p className="auth-page__subtitle">{t("auth.signup.subtitle")}</p>
      <SignupFields
        email={email} setEmail={setEmail} password={password} setPassword={setPassword}
        confirm={confirm} setConfirm={setConfirm} errors={errors} onEnter={handleSubmit}
      />
      <AuthSubmit
        label={t("auth.signup.submit")} busyLabel={t("auth.signup.submitting")}
        busy={submitting} disabled={!errors.valid} errorMessage={errorMessage} onClick={handleSubmit}
      />
      <p className="auth-page__switch">
        {t("auth.signup.haveAccount")} <Link href="/login">{t("auth.signup.loginLink")}</Link>
      </p>
    </main>
  );
}

type FieldProps = {
  email: string; setEmail: (v: string) => void;
  password: string; setPassword: (v: string) => void;
  confirm: string; setConfirm: (v: string) => void;
  errors: ReturnType<typeof fieldErrors>;
  onEnter: () => void;
};

/** The email, password and confirm inputs, each with its inline error. */
function SignupFields({ email, setEmail, password, setPassword, confirm, setConfirm, errors, onEnter }: FieldProps) {
  return (
    <div className="upload-form">
      <AuthField
        label={t("auth.field.email")} value={email} onChange={setEmail} error={errors.email}
        type="email" autoComplete="email" maxLength={EMAIL_MAX_CHARS}
      />
      <AuthField
        label={t("auth.field.newPassword")} value={password} onChange={setPassword} error={errors.password}
        type="password" autoComplete="new-password" maxLength={PASSWORD_MAX_CHARS}
      />
      <AuthField
        label={t("auth.field.confirmPassword")} value={confirm} onChange={setConfirm} error={errors.confirm}
        type="password" autoComplete="new-password" maxLength={PASSWORD_MAX_CHARS} onEnter={onEnter}
      />
    </div>
  );
}

/** Per-field messages, shown only once a field has content so the form is
 * not red on first load, plus whether the whole form may be submitted. */
function fieldErrors(email: string, password: string, confirm: string) {
  const emailError = email && !EMAIL_PATTERN.test(email.trim()) ? t("auth.field.emailInvalid") : undefined;
  const passwordError = password && password.length < PASSWORD_MIN_CHARS ? t("auth.field.passwordShort") : undefined;
  const confirmError = confirm && confirm !== password ? t("auth.field.confirmMismatch") : undefined;
  const filled = Boolean(email.trim() && password && confirm);
  return {
    email: emailError,
    password: passwordError,
    confirm: confirmError,
    valid: filled && !emailError && !passwordError && !confirmError,
  };
}
