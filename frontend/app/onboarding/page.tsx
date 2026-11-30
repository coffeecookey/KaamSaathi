// Onboarding screen: name, age, preferred language and the other languages
// the technician reads or writes. Saved to PUT /auth/me, which marks them
// onboarded; the chat page's guard sends them back here until they finish.
"use client";

import { useRouter } from "next/navigation";
import AuthSubmit from "@/components/AuthSubmit";
import OnboardingForm from "@/components/OnboardingForm";
import { putMe } from "@/lib/api";
import { saveProfile } from "@/lib/auth";
import { AGE_MAX, AGE_MIN } from "@/lib/config";
import { t } from "@/lib/i18n";
import { useAuthForm } from "@/lib/useAuthForm";
import { useAuthGuard } from "@/lib/useAuthGuard";
import { useOnboardingFields } from "@/lib/useOnboardingFields";

export default function OnboardingPage() {
  const router = useRouter();
  const { ready } = useAuthGuard(false);
  const fields = useOnboardingFields(ready);
  const { submitting, errorMessage, submit } = useAuthForm();

  const ageNumber = Number(fields.age);
  const ageValid = Number.isInteger(ageNumber) && ageNumber >= AGE_MIN && ageNumber <= AGE_MAX;
  const ageError = fields.age && !ageValid ? t("onboarding.age.invalid", { min: AGE_MIN, max: AGE_MAX }) : undefined;

  function handleSubmit() {
    void submit(async () => {
      // The preferred language must not repeat in other_languages, and it may
      // have been picked there before being promoted.
      const other_languages = fields.others.filter((tag) => tag !== fields.preferred);
      const name = fields.name.trim();
      saveProfile(await putMe({ name, age: ageNumber, preferred_language: fields.preferred, other_languages }));
      router.replace("/");
    });
  }

  if (!ready) return null;

  return (
    <main className="auth-page">
      <h1>{t("onboarding.heading")}</h1>
      <p className="auth-page__subtitle">{t("onboarding.subtitle")}</p>
      <OnboardingForm fields={fields} ageError={ageError} />
      <AuthSubmit
        label={t("onboarding.submit")} busyLabel={t("onboarding.submitting")}
        busy={submitting} disabled={!fields.name.trim() || !ageValid}
        errorMessage={errorMessage} onClick={handleSubmit}
      />
    </main>
  );
}
