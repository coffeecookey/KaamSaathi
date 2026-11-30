// Tappable scripted demo questions shown on the empty chat screen in
// DEMO_MODE (UC-16). Keep this list's wording in sync with the
// `_QUESTIONS` table in scripts/build_demo_cache.py -- these are the exact
// phrases the shipped data/demo_cache.json was recorded against.
import { t } from "@/lib/i18n";

const QUESTIONS = [
  "Mera split AC E4 error dikha raha hai",
  "AC mein kuch problem hai, samajh nahi aa raha kya karu",
  "इनडोर यूनिट से पानी टपक रहा है",
  "Outdoor unit ka capacitor kaise check karu?",
  "AR18TY3QBUA ko WiFi se kaise connect karein?",
  "AC la E4 error varudhu",
];

type Props = { onPick: (text: string) => void };

/** Renders the demo-mode question chips; tapping one sends it as a normal
 * typed turn (so the same `/chat` path and cache-matching logic run). */
export default function DemoChips({ onPick }: Props) {
  return (
    <div className="demo-chips">
      <p className="demo-chips__heading">{t("demo.chips.heading")}</p>
      <div className="demo-chips__list">
        {QUESTIONS.map((question) => (
          <button key={question} type="button" className="demo-chips__chip" onClick={() => onPick(question)}>
            {question}
          </button>
        ))}
      </div>
    </div>
  );
}
