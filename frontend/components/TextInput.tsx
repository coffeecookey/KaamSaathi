// Typed-question fallback. Exposes focus() via ref so error handlers (mic
// denied, empty transcript, ...) can redirect the technician here.
"use client";

import { forwardRef, useImperativeHandle, useRef } from "react";
import { TEXT_COUNTER_THRESHOLD, TEXT_MAX_CHARS } from "@/lib/config";
import { t } from "@/lib/i18n";

type Props = {
  value: string;
  onChange: (value: string) => void;
  onSubmit: () => void;
  disabled: boolean;
  placeholder?: string;
};

export type TextInputHandle = { focus: () => void };

/** Text box + send button, the non-voice path for asking a question. */
const TextInput = forwardRef<TextInputHandle, Props>(function TextInput({ value, onChange, onSubmit, disabled, placeholder }, ref) {
  const inputRef = useRef<HTMLInputElement>(null);
  useImperativeHandle(ref, () => ({ focus: () => inputRef.current?.focus() }));

  function handleKeyDown(e: React.KeyboardEvent) {
    if (e.key === "Enter" && value.trim() && !disabled) onSubmit();
  }

  return (
    <div className="text-input-bar">
      <input
        ref={inputRef}
        type="text"
        value={value}
        placeholder={placeholder ?? t("chat.input.placeholder")}
        disabled={disabled}
        maxLength={TEXT_MAX_CHARS}
        onChange={(e) => onChange(e.target.value)}
        onKeyDown={handleKeyDown}
      />
      {value.length > TEXT_COUNTER_THRESHOLD && (
        <span className="text-input-counter">{t("chat.input.counter", { count: value.length, max: TEXT_MAX_CHARS })}</span>
      )}
      <button type="button" disabled={disabled || !value.trim()} onClick={onSubmit}>
        Send
      </button>
    </div>
  );
});

export default TextInput;
