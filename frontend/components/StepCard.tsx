// One verified step: text, a source tag pill (manual page or ⚠ web), a
// speaker button that (re)plays the UC-09 TTS, and its citation card.
"use client";

import { useState } from "react";
import CitationCard from "@/components/CitationCard";
import WebSourceCard from "@/components/WebSourceCard";
import { t } from "@/lib/i18n";
import { cancel, isAvailable, speak } from "@/lib/tts";
import type { StepEvent } from "@/lib/types";

type Props = { step: StepEvent };

/** Renders this turn's one verified, citable step (UC-08). */
export default function StepCard({ step }: Props) {
  return (
    <div className="step-card" role="group" aria-label="Answer">
      <div className="step-card__header">
        <SourcePill source={step.source} />
        <SpeakerButton text={step.text} language={step.language} />
      </div>
      <p className="step-card__text">{step.text}</p>
      {step.source.type === "manual" ? <CitationCard source={step.source} /> : <WebSourceCard source={step.source} />}
    </div>
  );
}

function SourcePill({ source }: { source: StepEvent["source"] }) {
  const label = source.type === "manual" ? `📘 Manual${source.page != null ? ` · p. ${source.page}` : ""}` : "⚠ Web";
  return <span className="step-card__source-pill">{label}</span>;
}

/** 🔊/⏹ control that (re)plays or stops this step's TTS; hidden where
 * speechSynthesis isn't available, with a tooltip if it fails (UC-09). */
function SpeakerButton({ text, language }: { text: string; language: string }) {
  const [playing, setPlaying] = useState(false);
  const [failed, setFailed] = useState(false);

  if (!isAvailable()) return null;

  function handleClick() {
    if (playing) {
      cancel();
      setPlaying(false);
      return;
    }
    setFailed(false);
    speak(text, language, { onStart: () => setPlaying(true), onEnd: () => setPlaying(false) }).catch(() => {
      setPlaying(false);
      setFailed(true);
    });
  }

  return (
    <button
      type="button"
      aria-label={playing ? t("chat.tts.stop") : t("chat.tts.play")}
      title={failed ? t("chat.tts.error") : undefined}
      className="step-card__speaker"
      onClick={handleClick}
    >
      {playing ? "⏹" : "🔊"}
    </button>
  );
}
