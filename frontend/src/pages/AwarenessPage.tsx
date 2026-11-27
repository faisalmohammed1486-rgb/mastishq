import { useCallback, useEffect, useRef, useState, type ChangeEvent } from "react";
import {
  Camera,
  Eye,
  Pause,
  Play,
  ShieldAlert,
  ShieldCheck,
  Square,
  Upload,
  Volume2,
  VolumeX,
} from "lucide-react";
import { useAuth } from "../context/AuthContext";
import { analyzeEnvironmentFrame } from "../services/awareness";
import { listPatientConsents, updatePatientConsent } from "../services/patients";
import type {
  ConsentRecord,
  DetectedObjectItem,
  EnvironmentalAwarenessResponse,
} from "../types/api";

export function AwarenessPage() {
  const { activePatient } = useAuth();
  const [objectConsent, setObjectConsent] = useState<ConsentRecord | null>(null);
  const [cameraState, setCameraState] = useState<"idle" | "running" | "paused" | "denied">("idle");
  const [analyzing, setAnalyzing] = useState(false);
  const [narrationEnabled, setNarrationEnabled] = useState(false);
  const [includeCrops, setIncludeCrops] = useState(true);
  const [result, setResult] = useState<EnvironmentalAwarenessResponse | null>(null);
  const [previewUrl, setPreviewUrl] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const videoRef = useRef<HTMLVideoElement | null>(null);
  const overlayRef = useRef<HTMLCanvasElement | null>(null);
  const streamRef = useRef<MediaStream | null>(null);

  const loadConsent = useCallback(async () => {
    if (!activePatient) return;
    try {
      const consents = await listPatientConsents(activePatient.id);
      setObjectConsent(consents.find((c) => c.scope === "object_recognition") ?? null);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load object recognition consent.");
    }
  }, [activePatient]);

  useEffect(() => {
    void loadConsent();
  }, [loadConsent]);

  const stopCamera = useCallback(() => {
    if (streamRef.current) {
      streamRef.current.getTracks().forEach((t) => t.stop());
      streamRef.current = null;
    }
    setCameraState("idle");
    if (overlayRef.current) {
      const ctx = overlayRef.current.getContext("2d");
      ctx?.clearRect(0, 0, overlayRef.current.width, overlayRef.current.height);
    }
  }, []);

  useEffect(() => {
    return () => {
      if (streamRef.current) {
        streamRef.current.getTracks().forEach((t) => t.stop());
      }
      if (previewUrl) {
        URL.revokeObjectURL(previewUrl);
      }
    };
  }, [previewUrl]);

  const drawOverlayBoxes = useCallback((detections: DetectedObjectItem[]) => {
    const canvas = overlayRef.current;
    if (!canvas) return;
    const width = canvas.clientWidth || 640;
    const height = canvas.clientHeight || 360;
    canvas.width = width;
    canvas.height = height;

    const ctx = canvas.getContext("2d");
    if (!ctx) return;
    ctx.clearRect(0, 0, width, height);

    for (const item of detections) {
      const x = item.bbox.norm_x1 * width;
      const y = item.bbox.norm_y1 * height;
      const w = (item.bbox.norm_x2 - item.bbox.norm_x1) * width;
      const h = (item.bbox.norm_y2 - item.bbox.norm_y1) * height;

      ctx.strokeStyle = item.is_safety_notice ? "#fbbf24" : "#a78bfa";
      ctx.lineWidth = 3;
      ctx.strokeRect(x, y, w, h);

      const label = `${item.object_class.replace(/_/g, " ")} (${Math.round(item.confidence * 100)}%)`;
      ctx.font = "600 13px sans-serif";
      const textWidth = ctx.measureText(label).width + 12;
      const labelY = Math.max(0, y - 24);
      ctx.fillStyle = item.is_safety_notice ? "#78350f" : "#312e81";
      ctx.fillRect(x, labelY, textWidth, 22);
      ctx.fillStyle = "#f8fafc";
      ctx.fillText(label, x + 6, labelY + 15);
    }
  }, []);

  const speakDescriptions = useCallback(
    (detections: DetectedObjectItem[]) => {
      if (!narrationEnabled || detections.length === 0) return;
      if (typeof window === "undefined" || !("speechSynthesis" in window)) return;
      window.speechSynthesis.cancel();
      const summary = detections
        .slice(0, 2)
        .map((d) => d.contextual_description)
        .join(" ");
      const utterance = new SpeechSynthesisUtterance(summary);
      utterance.rate = 0.92;
      window.speechSynthesis.speak(utterance);
    },
    [narrationEnabled],
  );

  const runFrameAnalysis = useCallback(
    async (blob: Blob, filename = "awareness_frame.jpg") => {
      if (!activePatient || analyzing) return;
      setAnalyzing(true);
      setError(null);
      try {
        const res = await analyzeEnvironmentFrame(activePatient.id, blob, includeCrops, filename);
        setResult(res);
        drawOverlayBoxes(res.detections);
        speakDescriptions(res.detections);
      } catch (err) {
        setError(err instanceof Error ? err.message : "Environmental analysis failed.");
      } finally {
        setAnalyzing(false);
      }
    },
    [activePatient, analyzing, includeCrops, drawOverlayBoxes, speakDescriptions],
  );

  const captureLiveFrame = useCallback(async () => {
    if (!videoRef.current || cameraState !== "running") return;
    const video = videoRef.current;
    if (!video.videoWidth || !video.videoHeight) return;

    const canvas = document.createElement("canvas");
    canvas.width = video.videoWidth;
    canvas.height = video.videoHeight;
    const ctx = canvas.getContext("2d");
    if (!ctx) return;
    ctx.drawImage(video, 0, 0, canvas.width, canvas.height);

    const blob = await new Promise<Blob | null>((resolve) =>
      canvas.toBlob(resolve, "image/jpeg", 0.85),
    );
    if (blob) {
      await runFrameAnalysis(blob, "live_frame.jpg");
    }
  }, [cameraState, runFrameAnalysis]);

  useEffect(() => {
    if (cameraState !== "running") return;
    const timer = window.setInterval(() => {
      void captureLiveFrame();
    }, 3000);
    return () => window.clearInterval(timer);
  }, [cameraState, captureLiveFrame]);

  if (!activePatient) {
    return (
      <div className="rounded-3xl border border-navy-700/80 bg-navy-850/90 p-8 text-center text-slate-300">
        Select or create a patient profile to use Environmental Awareness.
      </div>
    );
  }

  const consentGranted = objectConsent?.status === "granted";

  const handleToggleConsent = async () => {
    setError(null);
    try {
      const nextStatus = consentGranted ? "revoked" : "granted";
      await updatePatientConsent(activePatient.id, "object_recognition", nextStatus);
      if (nextStatus === "revoked") {
        stopCamera();
        setResult(null);
      }
      await loadConsent();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Unable to update consent.");
    }
  };

  const handleStartCamera = async () => {
    setError(null);
    try {
      const stream = await navigator.mediaDevices.getUserMedia({
        video: { facingMode: "environment", width: { ideal: 960 }, height: { ideal: 540 } },
      });
      streamRef.current = stream;
      if (videoRef.current) {
        videoRef.current.srcObject = stream;
      }
      if (previewUrl) {
        URL.revokeObjectURL(previewUrl);
        setPreviewUrl(null);
      }
      setCameraState("running");
    } catch {
      setCameraState("denied");
      setError(
        "Camera access was denied or no camera was detected. You can still upload a photo below.",
      );
    }
  };

  const handleUploadPhoto = async (event: ChangeEvent<HTMLInputElement>) => {
    const file = event.target.files?.[0];
    if (!file) return;
    stopCamera();
    if (previewUrl) URL.revokeObjectURL(previewUrl);
    setPreviewUrl(URL.createObjectURL(file));
    await runFrameAnalysis(file, file.name);
    event.target.value = "";
  };

  return (
    <div className="space-y-8">
      {/* Consent Header */}
      <section className="rounded-3xl border border-navy-700/80 bg-navy-850/90 p-6 shadow-xl sm:p-8">
        <div className="flex flex-wrap items-center justify-between gap-4">
          <div className="flex items-start gap-3.5">
            <div className="flex h-12 w-12 shrink-0 items-center justify-center rounded-2xl bg-violet-500/20 text-violet-300 ring-1 ring-violet-400/35">
              <Eye className="h-6 w-6" aria-hidden="true" />
            </div>
            <div>
              <h2 className="text-2xl font-bold text-white">
                AI Environmental Awareness — {activePatient.display_name}
              </h2>
              <p className="mt-1 text-sm text-slate-300">
                Identifies everyday objects around the home and connects them with caregiver-approved
                memories. Frames are processed transiently and never saved.
              </p>
            </div>
          </div>

          <button
            type="button"
            onClick={() => void handleToggleConsent()}
            className={`min-h-12 rounded-xl px-5 text-sm font-semibold transition ${
              consentGranted
                ? "border border-emerald-400/40 bg-emerald-500/20 text-emerald-100 hover:bg-rose-500/25 hover:text-rose-100"
                : "bg-violet-500 text-white hover:bg-violet-400"
            }`}
          >
            {consentGranted
              ? "Object Recognition Enabled (Click to Revoke)"
              : "Enable Object Recognition Consent"}
          </button>
        </div>
      </section>

      {error && (
        <div
          role="alert"
          className="rounded-2xl border border-rose-400/40 bg-rose-500/15 px-5 py-4 text-sm text-rose-100"
        >
          {error}
        </div>
      )}

      {/* Live Camera + Overlay & Controls */}
      <section className="grid gap-6 lg:grid-cols-3">
        <div className="space-y-4 rounded-3xl border border-navy-700/80 bg-navy-850/90 p-6 shadow-xl lg:col-span-2">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div className="flex items-center gap-2.5">
              <Camera className="h-5 w-5 text-violet-300" aria-hidden="true" />
              <h3 className="text-lg font-semibold text-white">Live Environmental View</h3>
            </div>
            <span className="rounded-full bg-navy-900 px-3 py-1 text-xs font-medium capitalize text-violet-200">
              Camera: {cameraState}
            </span>
          </div>

          <div className="relative overflow-hidden rounded-2xl border border-navy-700 bg-navy-950">
            <video
              ref={videoRef}
              autoPlay
              playsInline
              muted
              className={`aspect-video w-full object-cover ${
                cameraState === "running" || cameraState === "paused" ? "block" : "hidden"
              }`}
            />
            {previewUrl && cameraState !== "running" && cameraState !== "paused" && (
              <img
                src={previewUrl}
                alt="Environmental preview"
                className="aspect-video w-full object-contain"
              />
            )}
            {!previewUrl && cameraState !== "running" && cameraState !== "paused" && (
              <div className="flex aspect-video flex-col items-center justify-center gap-2 p-6 text-center text-sm text-slate-400">
                <Camera className="h-9 w-9 text-violet-300/60" aria-hidden="true" />
                <span>
                  {cameraState === "denied"
                    ? "Camera permission unavailable. Upload a room or object photo instead."
                    : "Start the camera or upload a photo to identify familiar objects."}
                </span>
              </div>
            )}
            <canvas
              ref={overlayRef}
              className="pointer-events-none absolute inset-0 h-full w-full"
            />
          </div>

          <div className="flex flex-wrap items-center gap-3">
            {cameraState !== "running" && cameraState !== "paused" ? (
              <button
                type="button"
                disabled={!consentGranted}
                onClick={() => void handleStartCamera()}
                className="inline-flex min-h-11 items-center gap-2 rounded-xl bg-violet-500 px-4 text-sm font-semibold text-white hover:bg-violet-400 disabled:opacity-50"
              >
                <Play className="h-4 w-4" aria-hidden="true" />
                Start Camera
              </button>
            ) : (
              <>
                <button
                  type="button"
                  onClick={() =>
                    setCameraState((prev) => (prev === "running" ? "paused" : "running"))
                  }
                  className="inline-flex min-h-11 items-center gap-2 rounded-xl border border-violet-400/40 bg-violet-500/20 px-4 text-sm font-semibold text-violet-100"
                >
                  {cameraState === "running" ? (
                    <>
                      <Pause className="h-4 w-4" aria-hidden="true" />
                      Pause
                    </>
                  ) : (
                    <>
                      <Play className="h-4 w-4" aria-hidden="true" />
                      Resume
                    </>
                  )}
                </button>

                <button
                  type="button"
                  disabled={analyzing || cameraState !== "running"}
                  onClick={() => void captureLiveFrame()}
                  className="min-h-11 rounded-xl bg-violet-500 px-4 text-sm font-semibold text-white hover:bg-violet-400 disabled:opacity-50"
                >
                  {analyzing ? "Scanning..." : "Scan Now"}
                </button>

                <button
                  type="button"
                  onClick={stopCamera}
                  className="inline-flex min-h-11 items-center gap-2 rounded-xl border border-rose-400/40 bg-rose-500/15 px-4 text-sm font-semibold text-rose-100"
                >
                  <Square className="h-4 w-4" aria-hidden="true" />
                  Stop
                </button>
              </>
            )}

            <label
              className={`inline-flex min-h-11 cursor-pointer items-center gap-2 rounded-xl border border-navy-700 bg-navy-900 px-4 text-sm font-medium text-slate-200 hover:border-violet-400 ${
                !consentGranted ? "pointer-events-none opacity-50" : ""
              }`}
            >
              <Upload className="h-4 w-4" aria-hidden="true" />
              <span>Analyze Photo</span>
              <input
                type="file"
                accept="image/jpeg,image/png,image/webp"
                disabled={!consentGranted || analyzing}
                onChange={(e) => void handleUploadPhoto(e)}
                className="hidden"
              />
            </label>

            <button
              type="button"
              onClick={() => setNarrationEnabled((prev) => !prev)}
              className={`ml-auto inline-flex min-h-11 items-center gap-2 rounded-xl border px-4 text-xs font-semibold ${
                narrationEnabled
                  ? "border-violet-400 bg-violet-500/20 text-violet-100"
                  : "border-navy-700 bg-navy-900 text-slate-300"
              }`}
            >
              {narrationEnabled ? (
                <Volume2 className="h-4 w-4" aria-hidden="true" />
              ) : (
                <VolumeX className="h-4 w-4" aria-hidden="true" />
              )}
              <span>{narrationEnabled ? "Spoken Descriptions On" : "Spoken Descriptions Off"}</span>
            </button>
          </div>

          <label className="inline-flex items-center gap-2 text-xs text-slate-300">
            <input
              type="checkbox"
              checked={includeCrops}
              onChange={(e) => setIncludeCrops(e.target.checked)}
              className="h-4 w-4 accent-violet-500"
            />
            Include temporary in-memory object crops (never stored)
          </label>
        </div>

        {/* Contextual Detections Panel */}
        <div className="space-y-4 rounded-3xl border border-navy-700/80 bg-navy-850/90 p-6 shadow-xl">
          <div className="flex items-center justify-between">
            <h3 className="text-lg font-semibold text-white">Detected Objects & Cues</h3>
            {result && (
              <span className="text-xs text-slate-400">
                {result.degraded ? "Fallback" : result.model_name}
              </span>
            )}
          </div>

          {!consentGranted ? (
            <div className="rounded-2xl border border-amber-400/35 bg-amber-500/10 p-4 text-sm text-amber-100">
              Enable object recognition consent above to scan objects.
            </div>
          ) : !result ? (
            <div className="rounded-2xl border border-navy-700 bg-navy-900/70 p-5 text-sm text-slate-300">
              Detected objects and approved personal memory cues will appear here.
            </div>
          ) : (
            <div className="space-y-3">
              <p className="text-xs text-slate-300">{result.message}</p>

              {result.detections.map((item, idx) => (
                <article
                  key={`${item.object_class}-${idx}`}
                  className={`space-y-3 rounded-2xl border p-4 ${
                    item.is_safety_notice
                      ? "border-amber-400/50 bg-amber-500/10"
                      : "border-navy-700 bg-navy-900/90"
                  }`}
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="text-sm font-semibold capitalize text-white">
                      {item.object_class.replace(/_/g, " ")}
                    </span>
                    <span className="rounded-full bg-navy-800 px-2.5 py-0.5 text-xs text-violet-200">
                      {Math.round(item.confidence * 100)}%
                    </span>
                  </div>

                  {item.crop_base64 && (
                    <img
                      src={`data:image/jpeg;base64,${item.crop_base64}`}
                      alt={item.object_class}
                      className="h-24 w-full rounded-xl object-contain bg-navy-950"
                    />
                  )}

                  <p className="flex items-start gap-2 text-sm text-slate-100">
                    {item.is_safety_notice ? (
                      <ShieldAlert
                        className="mt-0.5 h-4 w-4 shrink-0 text-amber-300"
                        aria-hidden="true"
                      />
                    ) : (
                      <ShieldCheck
                        className="mt-0.5 h-4 w-4 shrink-0 text-violet-300"
                        aria-hidden="true"
                      />
                    )}
                    <span>{item.contextual_description}</span>
                  </p>

                  {item.related_memories.length > 0 && (
                    <div className="space-y-1.5 border-t border-navy-700/70 pt-2">
                      {item.related_memories.map((mem) => (
                        <div key={mem.id} className="rounded-lg bg-navy-950/80 p-2.5">
                          <p className="text-xs font-semibold text-violet-200">{mem.title}</p>
                          <p className="line-clamp-2 text-xs text-slate-300">{mem.description}</p>
                        </div>
                      ))}
                    </div>
                  )}
                </article>
              ))}
            </div>
          )}
        </div>
      </section>
    </div>
  );
}
