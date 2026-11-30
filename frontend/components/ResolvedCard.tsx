// Green confirmation bubble for a problem the technician reports as fixed
// (UC-10). `text` is fixed locale text; never LLM-generated.
type Props = { text: string };

/** Renders the fixed "problem resolved" text with a check mark. */
export default function ResolvedCard({ text }: Props) {
  return (
    <div className="bubble bubble--resolved" role="group" aria-label="Resolved">
      ✓ {text}
    </div>
  );
}
