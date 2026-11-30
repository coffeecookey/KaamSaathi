// Honest "not covered" message (UC-12): shown instead of a step when
// neither the manual nor the web gave a grounded, verified answer.
import { t } from "@/lib/i18n";

type Props = { text: string; webChecked: boolean };

/** Renders the fixed refusal text (never LLM-generated) with a subline
 * showing what was searched. */
export default function RefusalCard({ text, webChecked }: Props) {
  return (
    <div className="bubble bubble--refusal" role="group" aria-label="Refusal">
      <p className="bubble--refusal__text">ℹ {text}</p>
      <p className="bubble--refusal__subline">
        {t(webChecked ? "chat.refusal.checkedManualWeb" : "chat.refusal.checkedManual")}
      </p>
    </div>
  );
}
