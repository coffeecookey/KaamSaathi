// Fixed safety banner shown once per turn when a safety keyword matched
// the question or the step (UC-07), sticky above the answer.
type Props = { text: string };

/** Red ⚠ banner with the fixed SAFETY_BANNER text; never LLM-written. */
export default function SafetyBanner({ text }: Props) {
  return (
    <div className="safety-banner" role="alert">
      {text}
    </div>
  );
}
