// Web citation for a step: the ⚠ "not in official manual" header, the
// result's title/domain, a tappable link, and its quote (null once UC-07
// safety-restricts the step).
import { t } from "@/lib/i18n";
import type { WebSource } from "@/lib/types";

type Props = { source: WebSource };

/** Renders a web-sourced step's citation (UC-08). */
export default function WebSourceCard({ source }: Props) {
  return (
    <div className="web-source-card">
      <div className="web-source-card__header">{t("chat.source.webLabel")}</div>
      <div className="web-source-card__title">
        {source.title} {source.domain && `· ${source.domain}`}
      </div>
      {source.url && (
        <a href={source.url} target="_blank" rel="noreferrer" className="web-source-card__link">
          {source.url}
        </a>
      )}
      {source.quote && <blockquote className="web-source-card__quote">“{source.quote}”</blockquote>}
    </div>
  );
}
