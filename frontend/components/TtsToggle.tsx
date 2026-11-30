// Top-bar auto-play toggle for UC-09: flips ks_tts_auto in localStorage and
// remembers the choice; the StepCard speaker button always works regardless.
"use client";

import { useEffect, useState } from "react";
import { t } from "@/lib/i18n";
import { isAutoPlayEnabled, isAvailable, setAutoPlayEnabled } from "@/lib/tts";

/** 🔊/🔇 button that turns automatic step/followup/refusal/resolved speech on or off. */
export default function TtsToggle() {
  const [mounted, setMounted] = useState(false);
  const [enabled, setEnabled] = useState(isAutoPlayEnabled);

  // speechSynthesis only exists in the browser, so isAvailable() must wait
  // for the client mount to match the server's first render (no button).
  useEffect(() => setMounted(true), []);

  if (!mounted || !isAvailable()) return null;

  function toggle() {
    const next = !enabled;
    setAutoPlayEnabled(next);
    setEnabled(next);
  }

  return (
    <button
      type="button"
      aria-pressed={enabled}
      aria-label={enabled ? t("chat.tts.autoOn") : t("chat.tts.autoOff")}
      className="tts-toggle"
      onClick={toggle}
    >
      {enabled ? "🔊" : "🔇"}
    </button>
  );
}
