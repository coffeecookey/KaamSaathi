// Transient error banner. Shows a Retry button when the error is retryable.
import { t } from "@/lib/i18n";

type Props = {
  message: string;
  retryable: boolean;
  onRetry: () => void;
  onDismiss: () => void;
};

/** Error toast for a failed turn; offers Retry when the backend marked it so. */
export default function ErrorToast({ message, retryable, onRetry, onDismiss }: Props) {
  return (
    <div className="toast toast--error" role="alert">
      <span>{message}</span>
      {retryable && (
        <button type="button" onClick={onRetry}>
          {t("chat.retry")}
        </button>
      )}
      <button type="button" aria-label="Dismiss" onClick={onDismiss}>
        ×
      </button>
    </div>
  );
}
