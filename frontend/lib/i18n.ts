// Locale lookup for frontend-owned user-facing text. Mirrors backend's
// core/messages.py. Only `en` exists in the MVP.
import en from "@/locales/en.json";

type Vars = Record<string, string | number>;

const TABLE: Record<string, string> = en;

/** Look up `key`, substituting any `{name}` placeholders from `vars`. */
export function t(key: string, vars?: Vars): string {
  let text = TABLE[key] ?? key;
  for (const [name, value] of Object.entries(vars ?? {})) {
    text = text.replace(`{${name}}`, String(value));
  }
  return text;
}
