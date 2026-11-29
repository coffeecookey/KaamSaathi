// Right-aligned bubble showing what the technician said, with a mic or
// keyboard icon depending on how the turn was entered.
type Props = {
  transcript: string;
  inputMode: "voice" | "text";
};

/** Renders the technician's turn (transcript or typed text) as a chat bubble. */
export default function TranscriptBubble({ transcript, inputMode }: Props) {
  return (
    <div className="bubble bubble--technician" role="group" aria-label="Your message">
      <span aria-hidden="true">{inputMode === "voice" ? "🎤 " : "⌨️ "}</span>
      <span>{transcript}</span>
    </div>
  );
}
