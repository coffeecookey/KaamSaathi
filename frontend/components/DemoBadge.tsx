// Amber "DEMO MODE" pill shown in the top bar whenever the backend has no
// GROQ_API_KEY (UC-16). Tapping it explains why.
"use client";

import { useState } from "react";
import { t } from "@/lib/i18n";

/** Renders the DEMO MODE badge; tap shows what it means. */
export default function DemoBadge() {
  const [open, setOpen] = useState(false);
  return (
    <button type="button" className="demo-badge" onClick={() => setOpen((v) => !v)} aria-expanded={open}>
      {t("demo.badge")}
      {open && <span className="demo-badge__tooltip">{t("demo.badge.tooltip")}</span>}
    </button>
  );
}
