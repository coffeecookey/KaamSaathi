// Primary submit button for the account forms, with the failure panel
// underneath it. Shared by login, signup and onboarding.
"use client";

type Props = {
  label: string;
  busyLabel: string;
  busy: boolean;
  disabled: boolean;
  errorMessage: string;
  onClick: () => void;
};

/** Submit button that swaps to `busyLabel` while in flight. */
export default function AuthSubmit({ label, busyLabel, busy, disabled, errorMessage, onClick }: Props) {
  return (
    <>
      <button type="button" className="upload-form__submit" disabled={disabled || busy} onClick={onClick}>
        {busy ? busyLabel : label}
      </button>
      {errorMessage && <div className="upload-result upload-result--error">{errorMessage}</div>}
    </>
  );
}
