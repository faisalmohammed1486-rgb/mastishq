/**
 * VoiceRecorderPage — Phase 08 Familiar Voice Messages
 *
 * Allows an authorized caregiver or family member to:
 *  1. Record audio via the browser microphone
 *  2. Preview, pause/resume, and re-record
 *  3. Add a title, description, and optional family member / memory link
 *  4. Acknowledge the consent statement
 *  5. Upload the recording
 */

import {
  useCallback,
  useEffect,
  useRef,
  useState,
} from "react";
import {
  Mic,
  Square,
  Play,
  Pause,
  RotateCcw,
  Upload,
  CheckCircle,
  AlertCircle,
} from "lucide-react";
import { useAuth } from "../context/AuthContext";
import { uploadVoiceMessage } from "../services/voiceMessages";
import { listFamilyMembers } from "../services/patients";
import type { FamilyMember } from "../types/api";

type RecordingState =
  | "idle"
  | "requesting"
  | "recording"
  | "paused"
  | "preview"
  | "uploading"
  | "done"
  | "error";

export default function VoiceRecorderPage() {
  const { activePatient } = useAuth();

  // ── recording state ──────────────────────────────────────────────────────
  const [recState, setRecState] = useState<RecordingState>("idle");
  const [elapsed, setElapsed] = useState(0);
  const [audioBlob, setAudioBlob] = useState<Blob | null>(null);
  const [previewUrl, setPreviewUrl] = useState<string | null>(null);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [_uploadedId, setUploadedId] = useState<string | null>(null);

  // ── form fields ──────────────────────────────────────────────────────────
  const [title, setTitle] = useState("");
  const [description, setDescription] = useState("");
  const [consentChecked, setConsentChecked] = useState(false);
  const [selectedFmId, setSelectedFmId] = useState<string>("");
  const [familyMembers, setFamilyMembers] = useState<FamilyMember[]>([]);

  // ── refs ─────────────────────────────────────────────────────────────────
  const mediaRecorderRef = useRef<MediaRecorder | null>(null);
  const streamRef = useRef<MediaStream | null>(null);
  const chunksRef = useRef<BlobPart[]>([]);
  const timerRef = useRef<ReturnType<typeof setInterval> | null>(null);
  const previewAudioRef = useRef<HTMLAudioElement | null>(null);
  const [previewPlaying, setPreviewPlaying] = useState(false);

  // ── load family members ───────────────────────────────────────────────────
  useEffect(() => {
    if (!activePatient) return;
    listFamilyMembers(activePatient.id)
      .then(setFamilyMembers)
      .catch(() => {});
  }, [activePatient]);

  // ── cleanup on unmount ────────────────────────────────────────────────────
  useEffect(
    () => () => {
      if (timerRef.current) clearInterval(timerRef.current);
      if (previewUrl) URL.revokeObjectURL(previewUrl);
      streamRef.current?.getTracks().forEach((t) => t.stop());
    },
    [previewUrl],
  );

  // ── helpers ───────────────────────────────────────────────────────────────
  const startTimer = () => {
    timerRef.current = setInterval(
      () => setElapsed((s) => s + 1),
      1000,
    );
  };
  const stopTimer = () => {
    if (timerRef.current) {
      clearInterval(timerRef.current);
      timerRef.current = null;
    }
  };
  const formatTime = (s: number) =>
    `${String(Math.floor(s / 60)).padStart(2, "0")}:${String(s % 60).padStart(2, "0")}`;

  // ── recording controls ────────────────────────────────────────────────────
  const startRecording = useCallback(async () => {
    setErrorMsg(null);
    setRecState("requesting");
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      streamRef.current = stream;
      chunksRef.current = [];
      const mr = new MediaRecorder(stream, { mimeType: "audio/webm" });
      mr.ondataavailable = (e) => {
        if (e.data.size > 0) chunksRef.current.push(e.data);
      };
      mr.onstop = () => {
        const blob = new Blob(chunksRef.current, { type: "audio/webm" });
        setAudioBlob(blob);
        const url = URL.createObjectURL(blob);
        setPreviewUrl(url);
        setRecState("preview");
        stopTimer();
        stream.getTracks().forEach((t) => t.stop());
      };
      mediaRecorderRef.current = mr;
      mr.start(250);
      setElapsed(0);
      startTimer();
      setRecState("recording");
    } catch {
      setErrorMsg(
        "Microphone access was denied. Please allow microphone permission and try again.",
      );
      setRecState("error");
    }
  }, []);

  const pauseRecording = useCallback(() => {
    mediaRecorderRef.current?.pause();
    stopTimer();
    setRecState("paused");
  }, []);

  const resumeRecording = useCallback(() => {
    mediaRecorderRef.current?.resume();
    startTimer();
    setRecState("recording");
  }, []);

  const stopRecording = useCallback(() => {
    mediaRecorderRef.current?.stop();
    // onstop callback sets state
  }, []);

  const reRecord = useCallback(() => {
    if (previewUrl) URL.revokeObjectURL(previewUrl);
    setPreviewUrl(null);
    setAudioBlob(null);
    setElapsed(0);
    setPreviewPlaying(false);
    setRecState("idle");
  }, [previewUrl]);

  // ── preview playback ──────────────────────────────────────────────────────
  const togglePreview = useCallback(() => {
    if (!previewAudioRef.current) return;
    if (previewPlaying) {
      previewAudioRef.current.pause();
      setPreviewPlaying(false);
    } else {
      previewAudioRef.current.play();
      setPreviewPlaying(true);
    }
  }, [previewPlaying]);

  // ── upload ────────────────────────────────────────────────────────────────
  const handleUpload = async () => {
    if (!activePatient || !audioBlob) return;
    if (!title.trim()) {
      setErrorMsg("Please enter a title for the recording.");
      return;
    }
    if (!consentChecked) {
      setErrorMsg("Please acknowledge the consent statement before uploading.");
      return;
    }
    setRecState("uploading");
    setErrorMsg(null);
    try {
      const file = new File(
        [audioBlob],
        `voice-${Date.now()}.webm`,
        { type: "audio/webm" },
      );
      const result = await uploadVoiceMessage(activePatient.id, file, {
        title: title.trim(),
        description: description.trim() || undefined,
        family_member_id: selectedFmId || undefined,
      });
      setUploadedId(result.id);
      setRecState("done");
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Upload failed.");
      setRecState("preview");
    }
  };

  // ── render ────────────────────────────────────────────────────────────────
  if (!activePatient) {
    return (
      <div className="flex items-center justify-center min-h-96 text-slate-500">
        No patient selected. Please choose a patient first.
      </div>
    );
  }

  if (recState === "done") {
    return (
      <div className="max-w-lg mx-auto mt-20 text-center space-y-4">
        <CheckCircle className="w-16 h-16 text-emerald-500 mx-auto" />
        <h2 className="text-2xl font-bold text-slate-800">Recording uploaded!</h2>
        <p className="text-slate-500">
          The familiar voice message has been saved and is now available in the
          patient's audio library.
        </p>
        <button
          onClick={reRecord}
          className="mt-4 px-6 py-2 rounded-2xl bg-violet-600 text-white font-medium hover:bg-violet-700"
        >
          Record another message
        </button>
      </div>
    );
  }

  return (
    <div className="max-w-2xl mx-auto p-6 space-y-8">
      <div>
        <h1 className="text-2xl font-bold text-slate-800">
          Record a Familiar Voice Message
        </h1>
        <p className="text-slate-500 mt-1 text-sm">
          Share a warm, genuine recording for{" "}
          <strong>{activePatient.preferred_name}</strong>. Only voluntary
          recordings from people they know.
        </p>
      </div>

      {/* Recording card */}
      <div className="bg-white rounded-3xl shadow-sm border border-slate-100 p-8 flex flex-col items-center gap-6">
        {/* Timer */}
        <div
          className={`text-5xl font-mono font-semibold tabular-nums ${
            recState === "recording" ? "text-rose-500" : "text-slate-700"
          }`}
        >
          {formatTime(elapsed)}
        </div>

        {/* Waveform placeholder */}
        <div className="w-full h-10 rounded-xl bg-slate-50 border border-slate-100 flex items-center justify-center gap-0.5 overflow-hidden">
          {recState === "recording"
            ? Array.from({ length: 32 }).map((_, i) => (
                <span
                  key={i}
                  className="w-1 rounded bg-violet-400"
                  style={{
                    height: `${8 + Math.random() * 24}px`,
                    animation: "pulse 0.5s ease-in-out infinite alternate",
                  }}
                />
              ))
            : Array.from({ length: 32 }).map((_, i) => (
                <span
                  key={i}
                  className="w-1 rounded bg-slate-200"
                  style={{ height: "8px" }}
                />
              ))}
        </div>

        {/* Controls */}
        <div className="flex items-center gap-4">
          {recState === "idle" || recState === "error" ? (
            <button
              onClick={startRecording}
              className="w-16 h-16 rounded-full bg-rose-500 text-white flex items-center justify-center hover:bg-rose-600 shadow-lg transition-all"
              aria-label="Start recording"
            >
              <Mic className="w-7 h-7" />
            </button>
          ) : null}

          {recState === "requesting" ? (
            <div className="w-16 h-16 rounded-full bg-slate-200 flex items-center justify-center animate-pulse">
              <Mic className="w-7 h-7 text-slate-400" />
            </div>
          ) : null}

          {recState === "recording" ? (
            <>
              <button
                onClick={pauseRecording}
                className="w-14 h-14 rounded-full bg-amber-100 text-amber-700 flex items-center justify-center hover:bg-amber-200 transition-all"
                aria-label="Pause recording"
              >
                <Pause className="w-6 h-6" />
              </button>
              <button
                onClick={stopRecording}
                className="w-14 h-14 rounded-full bg-slate-800 text-white flex items-center justify-center hover:bg-slate-700 transition-all"
                aria-label="Stop recording"
              >
                <Square className="w-6 h-6" />
              </button>
            </>
          ) : null}

          {recState === "paused" ? (
            <>
              <button
                onClick={resumeRecording}
                className="w-14 h-14 rounded-full bg-violet-100 text-violet-700 flex items-center justify-center hover:bg-violet-200 transition-all"
                aria-label="Resume recording"
              >
                <Mic className="w-6 h-6" />
              </button>
              <button
                onClick={stopRecording}
                className="w-14 h-14 rounded-full bg-slate-800 text-white flex items-center justify-center hover:bg-slate-700 transition-all"
                aria-label="Stop recording"
              >
                <Square className="w-6 h-6" />
              </button>
            </>
          ) : null}

          {recState === "preview" || recState === "uploading" ? (
            <>
              <button
                onClick={togglePreview}
                className="w-14 h-14 rounded-full bg-emerald-100 text-emerald-700 flex items-center justify-center hover:bg-emerald-200 transition-all"
                aria-label={previewPlaying ? "Pause preview" : "Play preview"}
              >
                {previewPlaying ? (
                  <Pause className="w-6 h-6" />
                ) : (
                  <Play className="w-6 h-6" />
                )}
              </button>
              <button
                onClick={reRecord}
                className="w-14 h-14 rounded-full bg-slate-100 text-slate-600 flex items-center justify-center hover:bg-slate-200 transition-all"
                aria-label="Re-record"
              >
                <RotateCcw className="w-5 h-5" />
              </button>
            </>
          ) : null}
        </div>

        {/* Hidden audio for preview */}
        {previewUrl && (
          <audio
            ref={previewAudioRef}
            src={previewUrl}
            onEnded={() => setPreviewPlaying(false)}
            className="hidden"
          />
        )}

        <p className="text-xs text-slate-400">
          {recState === "idle" && "Press the microphone button to start."}
          {recState === "requesting" && "Requesting microphone access…"}
          {recState === "recording" && "Recording — press stop when finished."}
          {recState === "paused" && "Paused — press the mic to resume."}
          {recState === "preview" && "Preview your recording before uploading."}
          {recState === "uploading" && "Uploading…"}
        </p>
      </div>

      {/* Metadata form — shown only when in preview or uploading */}
      {(recState === "preview" || recState === "uploading") && (
        <div className="bg-white rounded-3xl shadow-sm border border-slate-100 p-6 space-y-5">
          <h2 className="text-lg font-semibold text-slate-800">
            Recording details
          </h2>

          {/* Title */}
          <div>
            <label className="block text-sm font-medium text-slate-700 mb-1">
              Title <span className="text-rose-500">*</span>
            </label>
            <input
              type="text"
              value={title}
              onChange={(e) => setTitle(e.target.value)}
              maxLength={255}
              placeholder="e.g. Good morning from your daughter"
              className="w-full px-4 py-2.5 rounded-xl border border-slate-200 text-sm focus:outline-none focus:ring-2 focus:ring-violet-400"
            />
          </div>

          {/* Description */}
          <div>
            <label className="block text-sm font-medium text-slate-700 mb-1">
              Description
            </label>
            <textarea
              value={description}
              onChange={(e) => setDescription(e.target.value)}
              rows={3}
              maxLength={2000}
              placeholder="A short note about this recording…"
              className="w-full px-4 py-2.5 rounded-xl border border-slate-200 text-sm focus:outline-none focus:ring-2 focus:ring-violet-400 resize-none"
            />
          </div>

          {/* Family member */}
          {familyMembers.length > 0 && (
            <div>
              <label className="block text-sm font-medium text-slate-700 mb-1">
                Related person (optional)
              </label>
              <select
                value={selectedFmId}
                onChange={(e) => setSelectedFmId(e.target.value)}
                className="w-full px-4 py-2.5 rounded-xl border border-slate-200 text-sm bg-white focus:outline-none focus:ring-2 focus:ring-violet-400"
              >
                <option value="">— Select a family member —</option>
                {familyMembers.map((fm) => (
                  <option key={fm.id} value={fm.id}>
                    {fm.full_name}
                    {fm.relationship_to_patient ? ` (${fm.relationship_to_patient})` : ""}
                  </option>
                ))}
              </select>
            </div>
          )}

          {/* Consent */}
          <div className="flex items-start gap-3 p-4 rounded-2xl bg-violet-50 border border-violet-100">
            <input
              id="consent"
              type="checkbox"
              checked={consentChecked}
              onChange={(e) => setConsentChecked(e.target.checked)}
              className="mt-0.5 w-5 h-5 accent-violet-600 cursor-pointer"
            />
            <label htmlFor="consent" className="text-sm text-slate-700 leading-snug cursor-pointer">
              I confirm that I am voluntarily providing this voice recording for
              use as a familiar voice message for{" "}
              <strong>{activePatient.preferred_name}</strong>. I consent to this
              recording being stored securely and played back for the patient by
              authorised caregivers. I understand that I or any authorised
              caregiver may revoke this consent at any time.
            </label>
          </div>

          {/* Error */}
          {errorMsg && (
            <div className="flex items-center gap-2 text-sm text-rose-600 bg-rose-50 px-4 py-3 rounded-xl">
              <AlertCircle className="w-4 h-4 shrink-0" />
              {errorMsg}
            </div>
          )}

          {/* Upload button */}
          <button
            onClick={handleUpload}
            disabled={recState === "uploading"}
            className="w-full py-3 rounded-2xl bg-violet-600 text-white font-semibold hover:bg-violet-700 disabled:opacity-50 flex items-center justify-center gap-2 transition-all"
          >
            {recState === "uploading" ? (
              <>
                <span className="w-4 h-4 border-2 border-white border-t-transparent rounded-full animate-spin" />
                Uploading…
              </>
            ) : (
              <>
                <Upload className="w-4 h-4" />
                Upload recording
              </>
            )}
          </button>
        </div>
      )}

      {/* Error banner for non-preview states */}
      {errorMsg && recState === "error" && (
        <div className="flex items-center gap-2 text-sm text-rose-600 bg-rose-50 px-4 py-3 rounded-xl">
          <AlertCircle className="w-4 h-4 shrink-0" />
          {errorMsg}
        </div>
      )}
    </div>
  );
}
