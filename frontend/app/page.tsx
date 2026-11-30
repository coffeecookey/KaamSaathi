// Chat page (UC-01/UC-08/UC-10): mic + text input, the technician's
// transcript bubbles, each turn's streamed result, a "+ New problem"
// reset, and error toasts. Turn logic lives in lib/useChatTurn.
"use client";

import { useSearchParams } from "next/navigation";
import { Suspense, useEffect, useRef, useState } from "react";
import ChatTopBar from "@/components/ChatTopBar";
import DemoChips from "@/components/DemoChips";
import ErrorToast from "@/components/ErrorToast";
import FollowupBubble from "@/components/FollowupBubble";
import MicButton from "@/components/MicButton";
import RefusalCard from "@/components/RefusalCard";
import ResolvedCard from "@/components/ResolvedCard";
import SafetyBanner from "@/components/SafetyBanner";
import StepCard from "@/components/StepCard";
import TextInput, { TextInputHandle } from "@/components/TextInput";
import TranscriptBubble from "@/components/TranscriptBubble";
import { COMPANY_DEFAULT } from "@/lib/config";
import { t } from "@/lib/i18n";
import { useAuthGuard } from "@/lib/useAuthGuard";
import { TranscriptMessage, useChatTurn } from "@/lib/useChatTurn";

/** `useSearchParams` needs a Suspense boundary at build time; the chat UI
 * itself is fully client-rendered, so there's nothing to show while
 * "suspended" in practice. */
export default function ChatPage() {
  return (
    <Suspense>
      <ChatPageInner />
    </Suspense>
  );
}

function ChatPageInner() {
  const company = useSearchParams().get("company") || COMPANY_DEFAULT;
  const { profile, ready } = useAuthGuard();
  const { messages, busy, error, send, retry, reset, notify, dismissError, lastInput, demoMode } = useChatTurn(company);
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

  // UC-11: the input bar hints that we're waiting on an answer to our
  // follow-up question, until the technician's next turn starts.
  const awaitingFollowupAnswer = Boolean(messages.at(-1)?.followup);

  // The guard redirects a signed-out or un-onboarded visitor; render nothing
  // until it has decided, so the chat never flashes before the redirect.
  if (!ready) return null;

  return (
    <main className="chat-page">
      <ChatTopBar demoMode={demoMode} technicianName={profile?.name} onReset={reset} />
      <div className="messages">
        {messages.length === 0 && demoMode && <DemoChips onPick={(question) => void send({ text: question })} />}
        {messages.map((m) => (
          <div key={m.id} className="turn">
            <TranscriptBubble transcript={m.transcript} inputMode={m.inputMode} entities={m.entities} retrieveMeta={m.retrieveMeta} />
            <TurnResult message={m} />
          </div>
        ))}
      </div>

      {error && <ErrorToast message={error.message} retryable={error.retryable} onRetry={retry} onDismiss={dismissError} />}

      <div className="composer">
        <MicButton
          disabled={busy || demoMode}
          transcribing={busy}
          title={demoMode ? t("chat.mic.demoTooltip") : undefined}
          onRecorded={(blob) => void send({ audio: blob })}
          onTooShort={() => notify(t("chat.mic.tooShort"))}
          onPermissionDenied={() => textInputRef.current?.focus()}
        />
        <TextInput
          ref={textInputRef}
          value={text}
          onChange={setText}
          onSubmit={handleTextSubmit}
          disabled={busy}
          placeholder={awaitingFollowupAnswer ? t("chat.input.placeholder.followup") : undefined}
        />
      </div>
    </main>
  );
}

/** Renders one turn's streamed outcome: the safety banner (if matched)
 * above whichever of step/followup/refusal/resolved/typing applies. */
function TurnResult({ message }: { message: TranscriptMessage }) {
  return (
    <>
      {message.warning && <SafetyBanner text={message.warning.text} />}
      {message.step && <StepCard step={message.step} />}
      {message.followup && <FollowupBubble question={message.followup.question} />}
      {message.refusal && <RefusalCard text={message.refusal.text} webChecked={message.refusal.web_checked} />}
      {message.resolved && <ResolvedCard text={message.resolved.text} />}
      {message.typing && !message.step && !message.followup && !message.refusal && !message.resolved && (
        <div className="typing-indicator">{t(message.typing === "web" ? "chat.typing.web" : "chat.typing.manual")}</div>
      )}
    </>
  );
}
