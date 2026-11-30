// speechSynthesis wrapper: speaks a step/followup/refusal/resolved event's
// text in its reply language, picking a matching voice and cancelling
// whatever was playing before (UC-09). No-ops where speechSynthesis isn't
// available.
import { TTS_AUTO_PLAY_KEY, TTS_PITCH, TTS_RATE, TTS_VOICE_WAIT_MS } from "@/lib/config";

const VOICE_LANG: Record<string, string> = {
  hi: "hi-IN", "hi-Latn": "hi-IN", en: "en-IN", ta: "ta-IN", te: "te-IN",
  bn: "bn-IN", mr: "mr-IN", kn: "kn-IN", ml: "ml-IN", gu: "gu-IN", pa: "pa-IN",
};

type SpeakHandlers = { onStart?: () => void; onEnd?: () => void };

function synth(): SpeechSynthesis | null {
  return typeof window !== "undefined" && "speechSynthesis" in window ? window.speechSynthesis : null;
}

/** Whether 🔊 controls should render at all (edge case: no speechSynthesis). */
export function isAvailable(): boolean {
  return synth() !== null;
}

/** Cancels any speech currently playing. */
export function cancel(): void {
  synth()?.cancel();
}

/** Reads the ks_tts_auto flag that gates automatic speech on a rendered
 * event (default true); the speaker button ignores this. */
export function isAutoPlayEnabled(): boolean {
  if (typeof window === "undefined") return true;
  return window.localStorage.getItem(TTS_AUTO_PLAY_KEY) !== "false";
}

/** Flips the ks_tts_auto flag and remembers the choice. */
export function setAutoPlayEnabled(enabled: boolean): void {
  window.localStorage.setItem(TTS_AUTO_PLAY_KEY, String(enabled));
}

/** Resolves getVoices(), waiting for the async `voiceschanged` event (up to
 * TTS_VOICE_WAIT_MS) the first time a browser reports no voices yet. */
function waitForVoices(engine: SpeechSynthesis): Promise<SpeechSynthesisVoice[]> {
  const ready = engine.getVoices();
  if (ready.length > 0) return Promise.resolve(ready);
  return new Promise((resolve) => {
    const timer = setTimeout(() => resolve(engine.getVoices()), TTS_VOICE_WAIT_MS);
    engine.addEventListener(
      "voiceschanged",
      () => {
        clearTimeout(timer);
        resolve(engine.getVoices());
      },
      { once: true }
    );
  });
}

function pickVoice(voices: SpeechSynthesisVoice[], tag: string): SpeechSynthesisVoice | undefined {
  return voices.find((v) => v.lang.startsWith(tag)) ?? voices.find((v) => v.lang.startsWith("hi-IN"));
}

/** Speaks `text` with a voice matched to `language` (falls back to a
 * hi-IN voice, then the browser default), cancelling any speech already in
 * progress. Rejects if the browser throws; the caller decides what to show. */
export async function speak(text: string, language: string, handlers?: SpeakHandlers): Promise<void> {
  const engine = synth();
  if (!engine) return;
  engine.cancel();
  const voices = await waitForVoices(engine);
  const tag = VOICE_LANG[language] ?? "en-IN";
  const utterance = new SpeechSynthesisUtterance(text);
  utterance.lang = tag;
  const voice = pickVoice(voices, tag);
  if (voice) utterance.voice = voice;
  utterance.rate = TTS_RATE;
  utterance.pitch = TTS_PITCH;
  if (handlers?.onStart) utterance.onstart = handlers.onStart;
  if (handlers?.onEnd) {
    // onerror also fires when a later speak() cancels this utterance, so a
    // StepCard that's mid-playback still clears its ⏹ state when interrupted.
    utterance.onend = handlers.onEnd;
    utterance.onerror = handlers.onEnd;
  }
  engine.speak(utterance);
}

/** Speaks `text` only if auto-play is on -- the UC-09 trigger for a step,
 * followup, refusal or resolved event rendering. Errors are swallowed:
 * there's no button here to show a tooltip on. */
export function autoSpeak(text: string, language: string): void {
  if (!isAutoPlayEnabled()) return;
  speak(text, language).catch(() => undefined);
}
