// Checkbox group for the other languages a technician reads or writes.
// Hides the already-chosen preferred language and caps the selection at
// OTHER_LANGUAGES_MAX, which the backend also enforces.
"use client";

import { OTHER_LANGUAGES_MAX } from "@/lib/config";
import { t } from "@/lib/i18n";
import { LANG_TAGS, type LangTag } from "@/lib/types";

type Props = {
  label: string;
  selected: LangTag[];
  exclude: LangTag;
  onChange: (selected: LangTag[]) => void;
};

/** Multi-select of up to OTHER_LANGUAGES_MAX further languages. */
export default function LanguagePicker({ label, selected, exclude, onChange }: Props) {
  function toggle(tag: LangTag): void {
    if (selected.includes(tag)) {
      onChange(selected.filter((item) => item !== tag));
      return;
    }
    if (selected.length >= OTHER_LANGUAGES_MAX) return;
    onChange([...selected, tag]);
  }

  return (
    <fieldset className="language-picker">
      <legend>{label}</legend>
      <p className="language-picker__hint">{t("onboarding.otherLanguages.hint", { max: OTHER_LANGUAGES_MAX })}</p>
      <div className="language-picker__options">
        {LANG_TAGS.filter((tag) => tag !== exclude).map((tag) => (
          <label key={tag} className="language-picker__option">
            <input type="checkbox" checked={selected.includes(tag)} onChange={() => toggle(tag)} />
            {t(`lang.${tag}`)}
          </label>
        ))}
      </div>
    </fieldset>
  );
}
