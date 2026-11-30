// Manual citation for a step: manual name, page + section, and the exact
// quote the manual uses, clamped to a few lines with a "Show more" toggle.
import { useState } from "react";
import type { ManualSource } from "@/lib/types";

type Props = { source: ManualSource };

/** Renders a manual-sourced step's citation (UC-08). */
export default function CitationCard({ source }: Props) {
  const [expanded, setExpanded] = useState(false);
  return (
    <div className="citation-card">
      <div className="citation-card__manual">{source.manual_name ?? "Manual"}</div>
      <div className="citation-card__location">
        {source.page != null && `Page ${source.page}`}
        {source.page != null && source.section && " · "}
        {source.section}
      </div>
      <blockquote className={expanded ? "citation-card__quote" : "citation-card__quote citation-card__quote--clamped"}>
        “{source.quote}”
      </blockquote>
      {!expanded && (
        <button type="button" className="citation-card__show-more" onClick={() => setExpanded(true)}>
          Show more
        </button>
      )}
    </div>
  );
}
