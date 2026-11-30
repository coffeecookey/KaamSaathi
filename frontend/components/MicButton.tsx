// Mic tap-to-record control for UC-01. State machine lives in
// lib/useMicRecorder; this just renders it.
"use client";

import { t } from "@/lib/i18n";
import { useMicRecorder } from "@/lib/useMicRecorder";

type Props = {
  disabled: boolean;
  transcribing: boolean;
  onRecorded: (blob: Blob) => void;
  onTooShort: () => void;
  onPermissionDenied: () => void;
  title?: string;
};

/** Tap-to-record mic button: red + countdown while recording, spinner
 * while the parent awaits a transcript, grey-with-slash if denied or
 * disabled (UC-16: greyed with a tooltip in demo mode). */
export default function MicButton({ disabled, transcribing, onRecorded, onTooShort, onPermissionDenied, title }: Props) {
  const { recording, secondsLeft, denied, toggle } = useMicRecorder({
    onRecorded,
    onTooShort,
    onPermissionDenied,
  });

  const label = transcribing
    ? t("chat.mic.transcribing")
    : recording
      ? t("chat.mic.recording")
      : denied
        ? t("chat.mic.permissionDenied")
        : t("chat.mic.idle");
  const state = transcribing ? "transcribing" : recording ? "recording" : denied ? "denied" : "idle";

  return (
    <button
      type="button"
      onClick={() => !disabled && !transcribing && toggle()}
      aria-disabled={disabled || transcribing}
      aria-label={label}
      title={title}
      data-state={state}
      className="mic-button"
    >
      {recording ? `${label} ${secondsLeft}s` : label}
    </button>
  );
}
