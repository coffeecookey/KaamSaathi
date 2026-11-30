// Top-bar button that starts a fresh session: clears session_id, history
// and the screen with no confirm dialog (UC-10).
import { t } from "@/lib/i18n";

type Props = { onClick: () => void };

/** Clears the current session and conversation for a new problem. */
export default function NewProblemButton({ onClick }: Props) {
  return (
    <button type="button" className="new-problem-button" onClick={onClick}>
      {t("chat.newProblem.button")}
    </button>
  );
}
