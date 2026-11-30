// The single follow-up question the agent asks before it has enough
// information to give a step (UC-11).
type Props = { question: string };

/** Renders the agent's one clarifying question. */
export default function FollowupBubble({ question }: Props) {
  return (
    <div className="bubble bubble--followup" role="group" aria-label="Follow-up question">
      {question}
    </div>
  );
}
