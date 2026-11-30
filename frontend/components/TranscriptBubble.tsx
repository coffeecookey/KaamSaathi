// Right-aligned bubble showing what the technician said, with a mic or
// keyboard icon depending on how the turn was entered, small chips for any
// model/error-code entities (UC-03), and a dev-only debug row for the UC-04
// retrieval signals (keywords/filter_used/best_sim).
import { t } from "@/lib/i18n";
import type { Entities, RetrieveDebugMeta } from "@/lib/types";

type Props = {
  transcript: string;
  inputMode: "voice" | "text";
  entities?: Entities;
  retrieveMeta?: RetrieveDebugMeta;
};

/** Renders the technician's turn (transcript or typed text) as a chat bubble. */
export default function TranscriptBubble({ transcript, inputMode, entities, retrieveMeta }: Props) {
  return (
    <div className="bubble bubble--technician" role="group" aria-label="Your message">
      <span aria-hidden="true">{inputMode === "voice" ? "🎤 " : "⌨️ "}</span>
      <span>{transcript}</span>
      {(entities?.model || entities?.error_code) && (
        <div className="bubble__chips">
          {entities.model && <span className="chip">{t("chat.chip.model", { value: entities.model })}</span>}
          {entities.error_code && <span className="chip">{t("chat.chip.error", { value: entities.error_code })}</span>}
        </div>
      )}
      {process.env.NODE_ENV !== "production" && retrieveMeta && <DebugRow meta={retrieveMeta} />}
    </div>
  );
}

/** Dev-only collapsible row showing the UC-04 retrieval debug signals. */
function DebugRow({ meta }: { meta: RetrieveDebugMeta }) {
  return (
    <details className="bubble__debug">
      <summary>Debug</summary>
      <span>
        {meta.keywords} · {meta.filter_used} · {meta.best_sim.toFixed(2)}
      </span>
    </details>
  );
}
