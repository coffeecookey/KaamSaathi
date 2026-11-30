// The onboarding questions: name, age, the preferred answer language and
// the other languages the technician reads or writes.
"use client";

import AuthField from "@/components/AuthField";
import LanguagePicker from "@/components/LanguagePicker";
import LanguageSelect from "@/components/LanguageSelect";
import { NAME_MAX_CHARS } from "@/lib/config";
import { t } from "@/lib/i18n";
import type { OnboardingFields } from "@/lib/useOnboardingFields";

type Props = {
  fields: OnboardingFields;
  ageError?: string;
};

/** The four onboarding fields, driven by useOnboardingFields' state. */
export default function OnboardingForm({ fields, ageError }: Props) {
  return (
    <div className="upload-form">
      <AuthField
        label={t("onboarding.name.label")} value={fields.name} onChange={fields.setName}
        maxLength={NAME_MAX_CHARS} autoComplete="name"
      />
      <AuthField
        label={t("onboarding.age.label")} value={fields.age} onChange={fields.setAge}
        type="number" error={ageError}
      />
      <LanguageSelect
        label={t("onboarding.preferred.label")} value={fields.preferred} onChange={fields.setPreferred}
      />
      <LanguagePicker
        label={t("onboarding.otherLanguages.label")}
        selected={fields.others.filter((tag) => tag !== fields.preferred)}
        exclude={fields.preferred}
        onChange={fields.setOthers}
      />
    </div>
  );
}
