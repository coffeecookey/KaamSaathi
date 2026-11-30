// Chat page (UC-01): mic + text input, the technician's transcript bubbles,
// and error toasts. Turn logic lives in lib/useChatTurn.
"use client";

import { useEffect, useRef, useState } from "react";
import ErrorToast from "@/components/ErrorToast";
import MicButton from "@/components/MicButton";
import TextInput, { TextInputHandle } from "@/components/TextInput";
import TranscriptBubble from "@/components/TranscriptBubble";
import { t } from "@/lib/i18n";
import { useChatTurn } from "@/lib/useChatTurn";

export default function ChatPage() {
  const { messages, busy, error, send, retry, notify, dismissError, lastInput } = useChatTurn();
  const [text, setText] = useState("");
  const textInputRef = useRef<TextInputHandle>(null);

  useEffect(() => {
    if (!error) return;
    textInputRef.current?.focus();
    if (lastInput?.text) setText(lastInput.text);
  }, [error, lastInput]);

  function handleTextSubmit() {
    if (!text.trim()) return;
    void send({ text });
    setText("");
  }

  return (
    <main className="chat-page">
      <div className="messages">
        {messages.map((m) => (
          <TranscriptBubble
            key={m.id}
            transcript={m.transcript}
            inputMode={m.inputMode}
            entities={m.entities}
            retrieveMeta={m.retrieveMeta}
          />
        ))}
      </div>

      {error && <ErrorToast message={error.message} retryable={error.retryable} onRetry={retry} onDismiss={dismissError} />}

      <div className="composer">
        <MicButton
          disabled={busy}
          transcribing={busy}
          onRecorded={(blob) => void send({ audio: blob })}
          onTooShort={() => notify(t("chat.mic.tooShort"))}
          onPermissionDenied={() => textInputRef.current?.focus()}
        />
        <TextInput ref={textInputRef} value={text} onChange={setText} onSubmit={handleTextSubmit} disabled={busy} />
      </div>
    </main>
  );
}
