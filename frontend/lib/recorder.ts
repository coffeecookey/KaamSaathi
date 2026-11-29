// Mic capture for UC-01: requests getUserMedia, records to a Blob, and
// auto-stops at MIC_MAX_DURATION_S. Holds no UI state.
import { AUDIO_MIME_ALLOWED, MIC_MAX_DURATION_S, MIC_MIN_DURATION_S } from "@/lib/config";

export class MicPermissionDeniedError extends Error {}

function pickMimeType(): string {
  const supported = AUDIO_MIME_ALLOWED.find((mime) => MediaRecorder.isTypeSupported(mime));
  if (!supported) throw new Error("No supported audio MIME type for MediaRecorder.");
  return supported;
}

/** One mic recording session: start() opens the mic, stop() closes it and
 * resolves the recorded Blob (or null if the clip was too short to send). */
export class Recorder {
  private mediaRecorder: MediaRecorder | null = null;
  private stream: MediaStream | null = null;
  private chunks: Blob[] = [];
  private startedAt = 0;
  private autoStopTimer: ReturnType<typeof setTimeout> | null = null;
  readonly mimeType: string;

  constructor() {
    this.mimeType = pickMimeType();
  }

  /** Request the mic and begin recording. Calls `onAutoStop` if the
   * MIC_MAX_DURATION_S limit is hit before the caller taps stop. */
  async start(onAutoStop: () => void): Promise<void> {
    try {
      this.stream = await navigator.mediaDevices.getUserMedia({ audio: true });
    } catch {
      throw new MicPermissionDeniedError();
    }
    this.chunks = [];
    this.mediaRecorder = new MediaRecorder(this.stream, { mimeType: this.mimeType });
    this.mediaRecorder.ondataavailable = (e) => {
      if (e.data.size > 0) this.chunks.push(e.data);
    };
    this.startedAt = Date.now();
    this.mediaRecorder.start();
    this.autoStopTimer = setTimeout(onAutoStop, MIC_MAX_DURATION_S * 1000);
  }

  /** Stop recording and release the mic. Returns null (discarding the
   * clip) if it was shorter than MIC_MIN_DURATION_S. */
  async stop(): Promise<Blob | null> {
    const durationS = (Date.now() - this.startedAt) / 1000;
    if (this.autoStopTimer) clearTimeout(this.autoStopTimer);
    const blob = await this.stopRecorder();
    this.stream?.getTracks().forEach((track) => track.stop());
    return durationS < MIC_MIN_DURATION_S ? null : blob;
  }

  private stopRecorder(): Promise<Blob> {
    return new Promise((resolve) => {
      const recorder = this.mediaRecorder;
      if (!recorder) {
        resolve(new Blob([], { type: this.mimeType }));
        return;
      }
      recorder.onstop = () => resolve(new Blob(this.chunks, { type: this.mimeType }));
      recorder.stop();
    });
  }
}
