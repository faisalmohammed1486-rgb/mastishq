import { useCallback, useEffect, useRef, useState, type ChangeEvent, type FormEvent } from "react";
import {
  Camera,
  CheckCircle2,
  HelpCircle,
  ShieldAlert,
  ShieldCheck,
  Trash2,
  Upload,
  UserPlus,
  Users,
} from "lucide-react";
import { AuthorizedImage } from "../components/AuthorizedImage";
import { useAuth } from "../context/AuthContext";
import { fetchBackendHealth } from "../services/health";
import {
  createFamilyMember,
  listPatientCaregivers,
  listPatientConsents,
  updatePatientConsent,
} from "../services/patients";
import {
  deletePersonBiometrics,
  enrollPersonPhotos,
  getNewPersonIntroduction,
  listPeople,
  recognizeCameraFrame,
  updatePersonEnrollmentConsent,
} from "../services/people";
import type { ConsentRecord, PersonProfile, RecognitionResponse } from "../types/api";
import { canManagePatientConsents } from "../utils/patientPermissions";

export function PeopleMemoryPage() {
  const { user, activePatient } = useAuth();
  const [people, setPeople] = useState<PersonProfile[]>([]);
  const [faceConsent, setFaceConsent] = useState<ConsentRecord | null>(null);
  const [faceRecognitionDemoMode, setFaceRecognitionDemoMode] = useState(false);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [speechNotice, setSpeechNotice] = useState<string | null>(null);
  const [canManageFamily, setCanManageFamily] = useState(false);
  const [canManageEnrollmentConsent, setCanManageEnrollmentConsent] = useState(false);

  // Add family member form
  const [fullName, setFullName] = useState("");
  const [relationship, setRelationship] = useState("");
  const [bio, setBio] = useState("");
  const [selectedEnrollmentPhotos, setSelectedEnrollmentPhotos] = useState<File[]>([]);
  const [confirmEnrollmentConsent, setConfirmEnrollmentConsent] = useState(false);
  const [creating, setCreating] = useState(false);
  const [success, setSuccess] = useState<string | null>(null);
  const enrollmentPhotoInputRef = useRef<HTMLInputElement | null>(null);

  // Enrollment upload
  const [enrollingId, setEnrollingId] = useState<string | null>(null);

  // Camera & recognition state
  const videoRef = useRef<HTMLVideoElement | null>(null);
  const streamRef = useRef<MediaStream | null>(null);
  const [cameraActive, setCameraActive] = useState(false);
  const [recognizing, setRecognizing] = useState(false);
  const [recognitionResult, setRecognitionResult] = useState<RecognitionResponse | null>(null);
  const announcedPersonIdRef = useRef<string | null>(null);
  const missingFaceFramesRef = useRef(0);

  const isPatientMode = user?.role === "patient";
  const isAdministrator = user?.role === "administrator";

  const loadDirectory = useCallback(async () => {
    if (!activePatient) return;
    setLoading(true);
    setError(null);
    try {
      const [dir, consents, caregivers] = await Promise.all([
        listPeople(activePatient.id),
        listPatientConsents(activePatient.id),
        user?.role === "caregiver"
          ? listPatientCaregivers(activePatient.id)
          : Promise.resolve([]),
      ]);
      setPeople(dir);
      setFaceConsent(consents.find((c) => c.scope === "face_recognition") ?? null);
      const relationship = caregivers.find(
        (caregiver) => caregiver.caregiver_user_id === user?.id && caregiver.status === "active",
      );
      setCanManageFamily(
        isAdministrator ||
          (relationship?.can_manage_memories === true &&
            (relationship.permission_level === "primary" ||
              relationship.permission_level === "contributor")),
      );
      setCanManageEnrollmentConsent(canManagePatientConsents(user, activePatient, caregivers));
    } catch (err) {
      setError(err instanceof Error ? err.message : "Unable to load People Memory.");
    } finally {
      setLoading(false);
    }
  }, [activePatient, isAdministrator, user]);

  const runRecognition = useCallback(
    async (blob: Blob, filename: string): Promise<RecognitionResponse | null> => {
      if (!activePatient) return null;
      setRecognizing(true);
      setError(null);
      try {
        return await recognizeCameraFrame(activePatient.id, blob, filename);
      } catch (err) {
        setError(err instanceof Error ? err.message : "Recognition request failed.");
        return null;
      } finally {
        setRecognizing(false);
      }
    },
    [activePatient],
  );

  const speakIntroduction = useCallback((introduction: string) => {
    if (
      typeof window === "undefined" ||
      !("speechSynthesis" in window) ||
      typeof SpeechSynthesisUtterance === "undefined"
    ) {
      setSpeechNotice("Spoken introductions are unavailable in this browser. Read the text on screen.");
      return;
    }

    window.speechSynthesis.cancel();
    const utterance = new SpeechSynthesisUtterance(introduction);
    utterance.rate = 0.9;
    utterance.onerror = (event) => {
      if (event.error !== "canceled" && event.error !== "interrupted") {
        setSpeechNotice("The introduction could not be played. Read the text on screen.");
      }
    };
    setSpeechNotice(null);
    window.speechSynthesis.speak(utterance);
  }, []);

  const stopCamera = useCallback(() => {
    if (streamRef.current) {
      streamRef.current.getTracks().forEach((track) => track.stop());
      streamRef.current = null;
    }
    window.speechSynthesis?.cancel();
    setCameraActive(false);
  }, []);

  useEffect(() => {
    void loadDirectory();
  }, [loadDirectory]);

  useEffect(() => {
    const controller = new AbortController();
    void fetchBackendHealth(controller.signal)
      .then((health) => setFaceRecognitionDemoMode(health.face_recognition_demo_mode))
      .catch((err) => {
        if (!controller.signal.aborted) {
          setError(err instanceof Error ? err.message : "Unable to load recognition settings.");
        }
      });
    return () => controller.abort();
  }, []);

  useEffect(() => {
    return () => {
      if (streamRef.current) {
        streamRef.current.getTracks().forEach((track) => track.stop());
      }
      window.speechSynthesis?.cancel();
    };
  }, []);

  const faceConsentGranted = faceConsent?.status === "granted";
  const faceRecognitionEnabled = faceRecognitionDemoMode
    ? faceConsent?.status !== "revoked"
    : faceConsentGranted;

  const handleTogglePatientConsent = async () => {
    if (!activePatient || !canManageEnrollmentConsent || faceRecognitionDemoMode) return;
    setError(null);
    try {
      const nextStatus = faceConsentGranted ? "revoked" : "granted";
      if (nextStatus === "revoked") stopCamera();
      await updatePatientConsent(activePatient.id, "face_recognition", nextStatus);
      setRecognitionResult(null);
      await loadDirectory();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Unable to update face recognition consent.");
    }
  };

  useEffect(() => {
    if (!cameraActive || !isPatientMode || !faceRecognitionEnabled || !activePatient) return;

    let stopped = false;
    let timer: ReturnType<typeof setTimeout> | null = null;

    const scanNextFrame = async () => {
      if (stopped) return;
      const video = videoRef.current;
      if (!video || video.readyState < 2 || video.videoWidth === 0) {
        timer = setTimeout(() => void scanNextFrame(), 500);
        return;
      }

      const canvas = document.createElement("canvas");
      canvas.width = video.videoWidth;
      canvas.height = video.videoHeight;
      const context = canvas.getContext("2d");
      if (!context) {
        setError("Camera frame could not be prepared for recognition.");
        timer = setTimeout(() => void scanNextFrame(), 3000);
        return;
      }
      context.drawImage(video, 0, 0, canvas.width, canvas.height);

      const blob = await new Promise<Blob | null>((resolve) =>
        canvas.toBlob(resolve, "image/jpeg", 0.85),
      );
      if (stopped) return;
      if (!blob) {
        setError("Camera frame could not be captured. Try stopping and restarting the camera.");
        timer = setTimeout(() => void scanNextFrame(), 3000);
        return;
      }

      const result = await runRecognition(blob, "camera_frame.jpg");
      if (stopped) return;
      if (result) {
        setRecognitionResult(result);
        if (result.status === "recognized" && result.person) {
          missingFaceFramesRef.current = 0;
          const introduction = getNewPersonIntroduction(
            result,
            announcedPersonIdRef.current,
          );
          if (introduction) {
            announcedPersonIdRef.current = result.person.id;
            speakIntroduction(introduction);
          }
        } else {
          missingFaceFramesRef.current += 1;
          if (missingFaceFramesRef.current >= 3) announcedPersonIdRef.current = null;
        }
      }
      const retryDelay = result
        ? faceRecognitionDemoMode
          ? 1500
          : 2500
        : faceRecognitionDemoMode
          ? 3000
          : 5000;
      timer = setTimeout(() => void scanNextFrame(), retryDelay);
    };

    announcedPersonIdRef.current = null;
    missingFaceFramesRef.current = 0;
    void scanNextFrame();
    return () => {
      stopped = true;
      if (timer) clearTimeout(timer);
      window.speechSynthesis?.cancel();
      announcedPersonIdRef.current = null;
      missingFaceFramesRef.current = 0;
    };
  }, [
    activePatient,
    cameraActive,
    faceRecognitionDemoMode,
    faceRecognitionEnabled,
    isPatientMode,
    runRecognition,
    speakIntroduction,
  ]);

  const handleAddPerson = async (event: FormEvent) => {
    event.preventDefault();
    if (!activePatient || !canManageFamily) return;

    const photos = selectedEnrollmentPhotos;
    if (photos.length > 0 && !faceRecognitionDemoMode && !faceConsentGranted) {
      setError("Enable patient-level face-recognition consent before adding face photos.");
      return;
    }
    if (photos.length > 0 && !faceRecognitionDemoMode && !canManageEnrollmentConsent) {
      setError("Only the patient or a consent-authorized caregiver can grant biometric consent.");
      return;
    }
    if (photos.length > 0 && !faceRecognitionDemoMode && !confirmEnrollmentConsent) {
      setError("Confirm that this family member has consented before enrolling their photos.");
      return;
    }

    setError(null);
    setSuccess(null);
    setCreating(true);
    try {
      const person = await createFamilyMember(activePatient.id, {
        full_name: fullName.trim(),
        relationship_to_patient: relationship.trim(),
        bio: bio.trim() || undefined,
      });
      setFullName("");
      setRelationship("");
      setBio("");
      setSelectedEnrollmentPhotos([]);
      setConfirmEnrollmentConsent(false);
      if (enrollmentPhotoInputRef.current) enrollmentPhotoInputRef.current.value = "";

      if (photos.length > 0) {
        try {
          if (!faceRecognitionDemoMode) {
            await updatePersonEnrollmentConsent(activePatient.id, person.id, "granted");
          }
          await enrollPersonPhotos(activePatient.id, person.id, photos);
        } catch (err) {
          await loadDirectory();
          const reason = err instanceof Error ? err.message : "Unknown enrollment error.";
          setError(
            `${person.full_name} was added, but photo enrollment failed: ${reason} You can retry from the family member profile after resolving the issue.`,
          );
          return;
        }
      }

      await loadDirectory();
      setSuccess(
        photos.length > 0
          ? `${person.full_name} was added and ${photos.length} face photo${photos.length === 1 ? "" : "s"} enrolled.`
          : `${person.full_name} was added. Add a clear face photo to enable camera recognition.`,
      );
    } catch (err) {
      setError(err instanceof Error ? err.message : "Unable to add family member.");
    } finally {
      setCreating(false);
    }
  };

  const handleTogglePersonConsent = async (person: PersonProfile) => {
    if (!activePatient || !canManageEnrollmentConsent || faceRecognitionDemoMode) return;
    setError(null);
    try {
      const next = person.enrollment_consent_status === "granted" ? "revoked" : "granted";
      await updatePersonEnrollmentConsent(activePatient.id, person.id, next);
      await loadDirectory();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Unable to update enrollment consent.");
    }
  };

  const handleEnrollFiles = async (personId: string, event: ChangeEvent<HTMLInputElement>) => {
    if (!activePatient || !canManageFamily) return;
    const fileList = event.target.files;
    if (!fileList || fileList.length === 0) return;
    setEnrollingId(personId);
    setError(null);
    try {
      await enrollPersonPhotos(activePatient.id, personId, Array.from(fileList));
      await loadDirectory();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Enrollment upload failed.");
    } finally {
      setEnrollingId(null);
      event.target.value = "";
    }
  };

  const handleDeleteBiometrics = async (personId: string) => {
    if (!activePatient || !canManageEnrollmentConsent) return;
    setError(null);
    try {
      await deletePersonBiometrics(activePatient.id, personId);
      await loadDirectory();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to delete biometric data.");
    }
  };

  const isRecognitionReady = (person: PersonProfile) => {
    const personEnrollmentEnabled = faceRecognitionDemoMode
      ? person.enrollment_consent_status !== "revoked"
      : person.enrollment_consent_status === "granted";
    return (
      faceRecognitionEnabled &&
      personEnrollmentEnabled &&
      person.embedding_count > 0
    );
  };

  const startCamera = async () => {
    setError(null);
    try {
      const stream = await navigator.mediaDevices.getUserMedia({
        video: {
          facingMode: { ideal: "environment" },
          width: { ideal: 640 },
          height: { ideal: 480 },
        },
      });
      streamRef.current = stream;
      if (videoRef.current) {
        videoRef.current.srcObject = stream;
      }
      setCameraActive(true);
    } catch {
      setError("Camera unavailable or permission denied. Check browser camera permissions and try again.");
    }
  };

  if (!activePatient) {
    return (
      <div className="rounded-3xl border border-navy-700/80 bg-navy-850/90 p-8 text-center text-slate-300">
        Select or create a patient profile to open People Memory.
      </div>
    );
  }

  return (
    <div className="space-y-8">
      {/* Patient-Level Biometric Consent Header */}
      <section className="rounded-3xl border border-navy-700/80 bg-navy-850/90 p-6 shadow-xl sm:p-8">
        <div className="flex flex-wrap items-center justify-between gap-4">
          <div className="flex items-start gap-3.5">
            <div className="flex h-12 w-12 shrink-0 items-center justify-center rounded-2xl bg-violet-500/20 text-violet-300 ring-1 ring-violet-400/35">
              <ShieldCheck className="h-6 w-6" aria-hidden="true" />
            </div>
            <div>
              <h2 className="text-2xl font-bold text-white">
                {isPatientMode ? "People Memory" : "Caregiver Family Setup"} —{" "}
                {activePatient.display_name}
              </h2>
              <p className="mt-1 text-sm text-slate-300">
                {faceRecognitionDemoMode
                  ? "Local demo: add a family member's photo directly. Camera matching runs only after the patient starts the camera."
                  : "Add trusted family details and photos here. Patient camera recognition only runs with consent and while the camera is on."}
              </p>
            </div>
          </div>

          {faceRecognitionDemoMode ? (
            <p className="rounded-xl border border-amber-400/30 bg-amber-500/10 px-4 py-3 text-sm text-amber-100">
              Local demo auto-enrollment is on. Use test photos only.
            </p>
          ) : canManageEnrollmentConsent ? (
            <button
              type="button"
              onClick={() => void handleTogglePatientConsent()}
              className={`min-h-12 rounded-xl px-5 text-sm font-semibold transition ${
                faceConsentGranted
                  ? "border border-emerald-400/40 bg-emerald-500/20 text-emerald-100 hover:bg-rose-500/25 hover:text-rose-100"
                  : "bg-violet-500 text-white hover:bg-violet-400"
              }`}
            >
              {faceConsentGranted
                ? "Face Recognition Enabled (Click to Revoke)"
                : "Enable Face Recognition Consent"}
            </button>
          ) : (
            <p className="text-sm text-slate-300">
              Face-recognition consent is managed by the patient or a primary caregiver.
            </p>
          )}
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
      {speechNotice && (
        <p role="status" className="rounded-xl bg-amber-500/10 px-4 py-3 text-sm text-amber-100">
          {speechNotice}
        </p>
      )}

      {/* Camera & Recognition Panel */}
      {isPatientMode && (
        <section className="grid gap-6 lg:grid-cols-2">
        <div className="space-y-4 rounded-3xl border border-navy-700/80 bg-navy-850/90 p-6 shadow-xl">
          <div className="flex items-center justify-between">
            <div className="flex items-center gap-2.5">
              <Camera className="h-5 w-5 text-violet-300" aria-hidden="true" />
              <h3 className="text-lg font-semibold text-white">Patient Camera</h3>
            </div>
            <span className="text-xs text-slate-400">Frames are not stored</span>
          </div>
          <p className="text-sm text-slate-300">
            While the camera is on, it checks continuously for an enrolled familiar person and
            speaks their name and relationship once. Unknown or uncertain faces are not announced.
          </p>

          <div className="overflow-hidden rounded-2xl border border-navy-700 bg-navy-950">
            <video
              ref={videoRef}
              autoPlay
              playsInline
              muted
              className={`aspect-video w-full object-cover ${cameraActive ? "block" : "hidden"}`}
            />
            {!cameraActive && (
              <div className="flex aspect-video flex-col items-center justify-center gap-2 p-6 text-center text-sm text-slate-400">
                <Camera className="h-8 w-8 text-violet-300/60" aria-hidden="true" />
                <span>Start the camera when the patient is ready to identify someone nearby.</span>
              </div>
            )}
          </div>

          <div className="flex flex-wrap gap-3">
            {!cameraActive ? (
              <button
                type="button"
                disabled={!faceRecognitionEnabled}
                onClick={() => void startCamera()}
                className="min-h-11 rounded-xl bg-violet-500 px-4 text-sm font-semibold text-white hover:bg-violet-400 disabled:opacity-50"
              >
                Start Camera & Introductions
              </button>
            ) : (
              <>
                <span className="inline-flex min-h-11 items-center text-sm text-emerald-200" aria-live="polite">
                  {recognizing ? "Checking who is nearby..." : "Listening for a familiar face"}
                </span>
                <button
                  type="button"
                  onClick={stopCamera}
                  className="min-h-11 rounded-xl border border-navy-700 bg-navy-900 px-4 text-sm font-medium text-slate-200"
                >
                  Stop Camera
                </button>
              </>
            )}

          </div>
        </div>

        {/* Recognition Status & Result Card */}
        <div className="flex flex-col justify-between rounded-3xl border border-navy-700/80 bg-navy-850/90 p-6 shadow-xl">
          <div className="space-y-4">
            <h3 className="text-lg font-semibold text-white">Recognition Status</h3>

            {!faceRecognitionEnabled ? (
              <div className="rounded-2xl border border-amber-400/35 bg-amber-500/10 p-5 text-sm text-amber-100">
                Face recognition was turned off for this patient.
              </div>
            ) : !recognitionResult ? (
              <div className="rounded-2xl border border-navy-700 bg-navy-900/70 p-6 text-sm text-slate-300">
                Ready. The rear-facing camera checks for family members with enrolled face photos
                when your device has one.
              </div>
            ) : recognitionResult.status === "recognized" && recognitionResult.person ? (
              <div className="space-y-4 rounded-2xl border border-emerald-400/40 bg-emerald-500/10 p-5">
                <div className="flex items-center justify-between gap-2">
                  <span className="inline-flex items-center gap-1.5 text-sm font-semibold text-emerald-200">
                    <CheckCircle2 className="h-5 w-5" aria-hidden="true" />
                    Recognized Family Member
                  </span>
                  {recognitionResult.confidence !== null && (
                    <span className="text-xs text-slate-300">
                      Similarity: {recognitionResult.confidence.toFixed(2)} (threshold{" "}
                      {recognitionResult.threshold_used})
                    </span>
                  )}
                </div>

                <p className="text-xl font-semibold text-white">
                  {recognitionResult.introduction}
                </p>
                <button
                  type="button"
                  onClick={() => speakIntroduction(recognitionResult.introduction)}
                  className="min-h-10 rounded-xl border border-emerald-400/40 px-4 text-sm font-semibold text-emerald-100"
                >
                  Repeat introduction
                </button>

                {recognitionResult.relevant_memories.length > 0 && (
                  <div className="space-y-2 border-t border-emerald-400/20 pt-3">
                    <p className="text-xs font-semibold tracking-wide text-emerald-200 uppercase">
                      Shared Verified Memories
                    </p>
                    {recognitionResult.relevant_memories.map((mem) => (
                      <div
                        key={mem.id}
                        className="rounded-xl border border-navy-700 bg-navy-900/90 p-3"
                      >
                        <p className="text-sm font-semibold text-white">{mem.title}</p>
                        <p className="text-xs text-slate-300">{mem.description}</p>
                      </div>
                    ))}
                  </div>
                )}

                <p className="flex items-start gap-2 text-xs text-slate-300">
                  <ShieldAlert className="mt-0.5 h-4 w-4 shrink-0 text-violet-300" aria-hidden="true" />
                  <span>{recognitionResult.safety_notice}</span>
                </p>
              </div>
            ) : (
              <div className="space-y-3 rounded-2xl border border-navy-700 bg-navy-900/90 p-5">
                <div className="flex items-center gap-2 text-violet-200">
                  <HelpCircle className="h-5 w-5" aria-hidden="true" />
                  <span className="text-sm font-semibold capitalize">
                    Result: {recognitionResult.status.replace("_", " ")}
                  </span>
                </div>
                <p className="text-base text-white">{recognitionResult.introduction}</p>
                {recognitionResult.status === "unknown" &&
                  recognitionResult.confidence === null && (
                    <p className="text-sm text-slate-300">
                      Check the family directory and add a clear face photo for that person. A photo
                      saved only as a memory is not enrolled automatically.
                    </p>
                  )}
                {recognitionResult.confidence !== null && (
                  <p className="text-xs text-slate-400">
                    Best similarity: {recognitionResult.confidence.toFixed(2)} (threshold{" "}
                    {recognitionResult.threshold_used})
                  </p>
                )}
                {recognitionResult.quality.issues.length > 0 && (
                  <p className="text-xs text-slate-300">
                    Quality notes: {recognitionResult.quality.issues.join(", ")}
                  </p>
                )}
                <p className="text-xs text-slate-400">{recognitionResult.safety_notice}</p>
              </div>
            )}
          </div>
        </div>
        </section>
      )}

      {/* Family Member Directory & Multi-Photo Enrollment */}
      <section className="space-y-6 rounded-3xl border border-navy-700/80 bg-navy-850/90 p-6 shadow-xl sm:p-8">
        <div className="flex items-center gap-3">
          <Users className="h-6 w-6 text-violet-300" aria-hidden="true" />
          <div>
            <h3 className="text-xl font-bold text-white">Family Member Directory & Enrollment</h3>
            <p className="text-xs text-slate-300">
              {faceRecognitionDemoMode
                ? "Add a clear family photo to make that person available to the patient camera."
                : "Enroll individuals with explicit consent and multiple clear photographs."}
            </p>
          </div>
        </div>

        {canManageFamily && (
          <>
            <form
              onSubmit={(e) => void handleAddPerson(e)}
              className="grid gap-4 rounded-2xl border border-navy-700 bg-navy-900/80 p-5 sm:grid-cols-3"
            >
              <input
                type="text"
                required
                value={fullName}
                onChange={(e) => setFullName(e.target.value)}
                placeholder="Full name (e.g. Rahul Rao)"
                className="min-h-11 rounded-xl border border-navy-700 bg-navy-950 px-4 text-sm text-white"
              />
              <input
                type="text"
                required
                value={relationship}
                onChange={(e) => setRelationship(e.target.value)}
                placeholder="Relationship (e.g. Son)"
                className="min-h-11 rounded-xl border border-navy-700 bg-navy-950 px-4 text-sm text-white"
              />
              <div className="flex gap-2">
                <input
                  type="text"
                  value={bio}
                  onChange={(e) => setBio(e.target.value)}
                  placeholder="Short note (optional)"
                  className="min-h-11 flex-1 rounded-xl border border-navy-700 bg-navy-950 px-4 text-sm text-white"
                />
                <button
                  type="submit"
                  disabled={creating}
                  className="inline-flex min-h-11 items-center gap-1.5 rounded-xl bg-violet-500 px-4 text-sm font-semibold text-white hover:bg-violet-400 disabled:opacity-60"
                >
                  <UserPlus className="h-4 w-4" aria-hidden="true" />
                  {creating ? "Adding..." : "Add"}
                </button>
              </div>

              <label className="block space-y-2 sm:col-span-3">
                <span className="text-sm font-medium text-slate-200">Face photos (optional)</span>
                <input
                  ref={enrollmentPhotoInputRef}
                  type="file"
                  multiple
                  accept="image/jpeg,image/png,image/webp"
                  disabled={
                    (!faceRecognitionDemoMode && !canManageEnrollmentConsent) ||
                    !faceRecognitionEnabled ||
                    creating
                  }
                  onChange={(event) => {
                    setSelectedEnrollmentPhotos(Array.from(event.target.files ?? []));
                    setConfirmEnrollmentConsent(false);
                  }}
                  className="block min-h-11 w-full rounded-xl border border-navy-700 bg-navy-950 px-3 py-2 text-sm text-slate-200 file:mr-3 file:rounded-lg file:border-0 file:bg-violet-500/20 file:px-3 file:py-1 file:text-xs file:font-semibold file:text-violet-100 disabled:cursor-not-allowed disabled:opacity-60"
                />
                <span className="block text-xs text-slate-400">
                  {faceRecognitionDemoMode
                    ? "Choose clear photos with one face per photo. In local demo mode, they are saved directly to this patient's profile and enrolled for camera matching."
                    : "Choose clear photos with one face per photo. They are uploaded and enrolled for recognition only after consent is confirmed."}
                </span>
              </label>

              {!faceRecognitionDemoMode && !canManageEnrollmentConsent && (
                <p className="text-xs text-amber-100 sm:col-span-3">
                  The patient, primary caregiver, or consent-authorized caregiver must grant
                  patient-level and individual biometric consent first. Then add photos here or
                  use Enroll Photos on this family member's profile.
                </p>
              )}
              {!faceRecognitionDemoMode &&
                canManageEnrollmentConsent &&
                !faceConsentGranted && (
                <p className="text-xs text-amber-100 sm:col-span-3">
                  Enable patient-level face-recognition consent above before selecting photos.
                </p>
              )}
              {selectedEnrollmentPhotos.length > 0 && !faceRecognitionDemoMode && (
                <>
                  <p className="text-xs text-slate-300 sm:col-span-3" role="status">
                    {selectedEnrollmentPhotos.length} photo
                    {selectedEnrollmentPhotos.length === 1 ? "" : "s"} selected.
                  </p>
                  <label className="inline-flex items-start gap-2 text-sm text-slate-200 sm:col-span-3">
                    <input
                      type="checkbox"
                      required
                      checked={confirmEnrollmentConsent}
                      onChange={(event) => setConfirmEnrollmentConsent(event.target.checked)}
                      className="mt-1 h-4 w-4 accent-violet-500"
                    />
                    <span>
                      I confirm that this family member has explicitly consented to face
                      recognition.
                    </span>
                  </label>
                </>
              )}
            </form>
            <p className="text-sm text-slate-300">
              {faceRecognitionDemoMode
                ? "Add a family member and select a photo in the same form; the photo is stored in this patient's profile and used for recognition."
                : "Add a family member and optionally enroll their photos in one step. If consent is not ready, add the profile first; an authorized user can grant consent and photos can be enrolled afterward."}
            </p>
          </>
        )}

        {success && (
          <p role="status" className="rounded-xl bg-emerald-500/10 px-4 py-3 text-sm text-emerald-100">
            {success}
          </p>
        )}

        {loading ? (
          <p className="text-sm text-slate-300">Loading directory...</p>
        ) : people.length === 0 ? (
          <p className="text-sm text-slate-400">No family members added yet.</p>
        ) : (
          <div className="grid gap-5 md:grid-cols-2">
            {people.map((person) => (
              <article
                key={person.id}
                className="flex flex-col justify-between gap-4 rounded-2xl border border-navy-700 bg-navy-900/90 p-5"
              >
                <div className="space-y-3">
                  <div className="flex flex-wrap items-start justify-between gap-2">
                    <div>
                      <h4 className="text-lg font-semibold text-white">{person.full_name}</h4>
                      <p className="text-sm text-violet-200">{person.relationship_to_patient}</p>
                    </div>
                    <div className="flex flex-wrap gap-1.5 text-xs">
                      <span
                        className={`rounded-full px-2.5 py-0.5 font-medium ${
                          isRecognitionReady(person)
                            ? "bg-emerald-500/20 text-emerald-200"
                            : "bg-amber-500/20 text-amber-200"
                        }`}
                      >
                        {isRecognitionReady(person)
                          ? "Recognition ready"
                          : person.embedding_count > 0
                            ? faceRecognitionDemoMode
                              ? "Recognition unavailable"
                              : "Consent needed"
                            : "Photo needed"}
                      </span>
                      {!faceRecognitionDemoMode && (
                        <span className="rounded-full bg-navy-800 px-2.5 py-0.5 text-slate-200">
                          Consent: {person.enrollment_consent_status}
                        </span>
                      )}
                      <span className="rounded-full bg-navy-800 px-2.5 py-0.5 text-violet-200">
                        {person.embedding_count} embeddings
                      </span>
                    </div>
                  </div>

                  {person.bio && <p className="text-xs text-slate-300">{person.bio}</p>}

                  {person.enrollment_photos.length > 0 && (
                    <div className="grid grid-cols-3 gap-2">
                      {person.enrollment_photos.map((photo) => (
                        <AuthorizedImage
                          key={photo.id}
                          patientId={person.patient_id}
                          memoryId={null}
                          imageId={photo.id}
                          directApiPath={`/api/v1/patients/${person.patient_id}/people/${person.id}/photos/${photo.id}`}
                          alt={person.full_name}
                          className="h-24 w-full rounded-xl object-cover"
                        />
                      ))}
                    </div>
                  )}
                </div>

                {(canManageFamily || canManageEnrollmentConsent) && (
                  <div className="flex flex-wrap items-center gap-2 border-t border-navy-700/70 pt-3">
                    {canManageEnrollmentConsent && !faceRecognitionDemoMode && (
                      <button
                        type="button"
                        onClick={() => void handleTogglePersonConsent(person)}
                        className="min-h-10 rounded-xl border border-navy-700 bg-navy-950 px-3 text-xs font-semibold text-slate-200 hover:border-violet-400"
                      >
                        {person.enrollment_consent_status === "granted"
                          ? "Revoke Consent"
                          : "Grant Consent"}
                      </button>
                    )}

                    {canManageFamily &&
                    (faceRecognitionDemoMode
                      ? faceRecognitionEnabled &&
                        person.enrollment_consent_status !== "revoked"
                      : person.enrollment_consent_status === "granted" &&
                        faceConsentGranted) ? (
                      <label className="inline-flex min-h-10 cursor-pointer items-center gap-1.5 rounded-xl bg-violet-500/20 px-3 text-xs font-semibold text-violet-100 hover:bg-violet-500/35">
                        <Upload className="h-3.5 w-3.5" aria-hidden="true" />
                        <span>
                          {enrollingId === person.id ? "Enrolling..." : "Enroll Photos"}
                        </span>
                        <input
                          type="file"
                          multiple
                          accept="image/jpeg,image/png,image/webp"
                          disabled={enrollingId === person.id}
                          onChange={(e) => void handleEnrollFiles(person.id, e)}
                          className="hidden"
                        />
                      </label>
                    ) : canManageFamily ? (
                      <p className="text-xs text-amber-100">
                        {faceRecognitionDemoMode
                          ? "Photo enrollment is unavailable for this profile."
                          : "Photo enrollment is waiting for patient and person consent."}
                      </p>
                    ) : null}

                    {canManageEnrollmentConsent && (
                      <button
                        type="button"
                        onClick={() => void handleDeleteBiometrics(person.id)}
                        className="ml-auto inline-flex min-h-10 items-center gap-1 rounded-xl border border-rose-400/30 bg-rose-500/10 px-3 text-xs font-medium text-rose-200 hover:bg-rose-500/20"
                      >
                        <Trash2 className="h-3.5 w-3.5" aria-hidden="true" />
                        Delete Biometrics
                      </button>
                    )}
                  </div>
                )}
              </article>
            ))}
          </div>
        )}
      </section>
    </div>
  );
}
