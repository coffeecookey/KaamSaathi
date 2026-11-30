// Hook backing MicButton: owns the Recorder instance, the 30s countdown,
// and translates start/stop/auto-stop into the callbacks the UI needs.
import { useEffect, useRef, useState } from "react";
import { MIC_MAX_DURATION_S } from "@/lib/config";
import { MicPermissionDeniedError, Recorder } from "@/lib/recorder";
import { cancel as cancelSpeech } from "@/lib/tts";

type Callbacks = {
  onRecorded: (blob: Blob) => void;
  onTooShort: () => void;
  onPermissionDenied: () => void;
};

export function useMicRecorder({ onRecorded, onTooShort, onPermissionDenied }: Callbacks) {
  const [recording, setRecording] = useState(false);
  const [secondsLeft, setSecondsLeft] = useState(MIC_MAX_DURATION_S);
  const [denied, setDenied] = useState(false);
  const recorderRef = useRef<Recorder | null>(null);
  const tickRef = useRef<ReturnType<typeof setInterval> | null>(null);

  useEffect(() => {
    return () => {
      if (tickRef.current) clearInterval(tickRef.current);
    };
  }, []);

  async function stop() {
    if (tickRef.current) clearInterval(tickRef.current);
    const blob = await recorderRef.current?.stop();
    recorderRef.current = null;
    setRecording(false);
    if (!blob) onTooShort();
    else onRecorded(blob);
  }

  async function start() {
    cancelSpeech(); // UC-09: any TTS playing stops the moment a new recording starts
    const recorder = new Recorder();
    try {
      await recorder.start(stop);
    } catch (err) {
      if (err instanceof MicPermissionDeniedError) {
        setDenied(true);
        onPermissionDenied();
      }
      return;
    }
    recorderRef.current = recorder;
    setSecondsLeft(MIC_MAX_DURATION_S);
    setRecording(true);
    tickRef.current = setInterval(() => setSecondsLeft((s) => Math.max(0, s - 1)), 1000);
  }

  function toggle() {
    if (recording) void stop();
    else void start();
  }

  return { recording, secondsLeft, denied, toggle };
}
