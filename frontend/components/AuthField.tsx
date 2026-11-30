// One labelled input for the account forms, with an optional inline error
// under it. The app's other errors are page-level toasts; forms need per-field.
"use client";

type Props = {
  label: string;
  value: string;
  onChange: (value: string) => void;
  type?: "text" | "email" | "password" | "number";
  error?: string;
  autoComplete?: string;
  maxLength?: number;
  onEnter?: () => void;
};

/** A labelled text/password/number field; shows `error` beneath when set. */
export default function AuthField({
  label,
  value,
  onChange,
  type = "text",
  error,
  autoComplete,
  maxLength,
  onEnter,
}: Props) {
  return (
    <label className="upload-form__field">
      {label}
      <input
        type={type}
        value={value}
        autoComplete={autoComplete}
        maxLength={maxLength}
        aria-invalid={Boolean(error)}
        onChange={(e) => onChange(e.target.value)}
        onKeyDown={(e) => e.key === "Enter" && onEnter?.()}
      />
      {error && <span className="auth-field__error">{error}</span>}
    </label>
  );
}
