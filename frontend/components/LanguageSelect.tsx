// Dropdown of the Part 0 language tags, used for the preferred language in
// onboarding. Option labels come from the `lang.<tag>` locale keys.
"use client";

import { t } from "@/lib/i18n";
import { LANG_TAGS, type LangTag } from "@/lib/types";

type Props = {
  label: string;
  value: LangTag;
  onChange: (value: LangTag) => void;
};

/** Single-select of one language tag from the Part 0 list. */
export default function LanguageSelect({ label, value, onChange }: Props) {
  return (
    <label className="upload-form__field">
      {label}
      <select value={value} onChange={(e) => onChange(e.target.value as LangTag)}>
        {LANG_TAGS.map((tag) => (
          <option key={tag} value={tag}>
            {t(`lang.${tag}`)}
          </option>
        ))}
      </select>
    </label>
  );
}
