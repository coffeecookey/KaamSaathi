// Chat screen top bar: the "+ New problem" reset on the left, and the demo
// badge, TTS toggle and profile link on the right.
"use client";

import Link from "next/link";
import DemoBadge from "@/components/DemoBadge";
import NewProblemButton from "@/components/NewProblemButton";
import TtsToggle from "@/components/TtsToggle";
import { t } from "@/lib/i18n";

type Props = {
  demoMode: boolean;
  technicianName?: string | null;
  onReset: () => void;
};

/** The chat page's header row. */
export default function ChatTopBar({ demoMode, technicianName, onReset }: Props) {
  const firstName = technicianName?.trim().split(/\s+/)[0];
  return (
    <header className="chat-topbar">
      <NewProblemButton onClick={onReset} />
      <div className="chat-topbar__right">
        {demoMode && <DemoBadge />}
        <TtsToggle />
        <Link className="profile-link" href="/profile" title={t("profile.heading")}>
          {firstName || t("profile.heading")}
        </Link>
      </div>
    </header>
  );
}
