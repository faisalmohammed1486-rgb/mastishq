import { useCallback, useEffect, useRef, useState, type FormEvent } from "react";
import {
  CheckCircle2,
  Clock,
  FilePlus2,
  History,
  Upload,
  MailPlus,
  Mic,
  RefreshCw,
  Send,
  ShieldCheck,
  UserCheck,
  UserX,
  Users,
  XCircle,
} from "lucide-react";
import { AuthorizedImage } from "../components/AuthorizedImage";
import { useAuth } from "../context/AuthContext";
import {
  acceptInvitation,
  beginContributionReview,
  createContribution,
  createPatientInvitation,
  fetchCaregiverDashboard,
  listMyInvitations,
  rejectInvitation,
  reviewContribution,
  revokeCaregiverAccess,
  revokePatientInvitation,
  submitContribution,
  uploadVoiceMessage,
} from "../services/contributions";
import { listMemoryCategories, uploadMemoryPhotograph } from "../services/memories";
import { updateCaregiverRelationship } from "../services/patients";
import type {
  CaregiverDashboard,
  CaregiverInvitation,
  CaregiverRelationship,
  ContributionItem,
  MemoryCategory,
  PermissionLevel,
} from "../types/api";

type QueueTab = "pending" | "draft" | "approved" | "rejected";

type PendingContributionMedia = {
  patientId: string;
  memoryId: string;
  submitImmediately: boolean;
  photoUploaded: boolean;
  voiceUploaded: boolean;
};

const MAX_MEDIA_FILE_SIZE_BYTES = 10 * 1024 * 1024;
const PHOTO_MIME_BY_EXTENSION: Record<string, string> = {
  jpg: "image/jpeg",
  jpeg: "image/jpeg",
  png: "image/png",
  webp: "image/webp",
};
const AUDIO_MIME_BY_EXTENSION: Record<string, string> = {
  webm: "audio/webm",
  wav: "audio/wav",
  mp3: "audio/mpeg",
  m4a: "audio/mp4",
  ogg: "audio/ogg",
};
const ALLOWED_AUDIO_MIME_TYPES = new Set([
  "audio/webm",
  "video/webm",
  "audio/wav",
  "audio/x-wav",
  "audio/wave",
  "audio/mpeg",
  "audio/mp3",
  "audio/mp4",
  "audio/m4a",
  "audio/x-m4a",
  "audio/ogg",
]);

function prepareMediaFile(
  file: File,
  extensionTypes: Record<string, string>,
  allowedTypes: Set<string>,
  label: string,
): File {
  if (file.size === 0) {
    throw new Error(`${label} file is empty. Choose another file.`);
  }
  if (file.size > MAX_MEDIA_FILE_SIZE_BYTES) {
    throw new Error(`${label} must be 10 MB or smaller.`);
  }
  const extension = file.name.split(".").pop()?.toLowerCase() ?? "";
  const detectedType = file.type.toLowerCase().split(";")[0];
  const mimeType = allowedTypes.has(detectedType)
    ? detectedType
    : extensionTypes[extension];
  if (!mimeType || !allowedTypes.has(mimeType)) {
    throw new Error(`${label} format is not supported. Check the formats listed below the field.`);
  }
  return file.type === mimeType
    ? file
    : new File([file], file.name, { type: mimeType, lastModified: file.lastModified });
}

function formatFileSize(bytes: number): string {
  return bytes < 1024 * 1024
    ? `${Math.max(1, Math.round(bytes / 1024))} KB`
    : `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}

export function CaregiverNetworkPage() {
  const { user, activePatient } = useAuth();
  const [dashboard, setDashboard] = useState<CaregiverDashboard | null>(null);
  const [myInvites, setMyInvites] = useState<CaregiverInvitation[]>([]);
  const [categories, setCategories] = useState<MemoryCategory[]>([]);
  const [queueTab, setQueueTab] = useState<QueueTab>("pending");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [reviewFeedback, setReviewFeedback] = useState<{ kind: "success" | "error"; message: string } | null>(null);

  // Invitation form state
  const [inviteEmail, setInviteEmail] = useState("");
  const [inviteName, setInviteName] = useState("");
  const [inviteRelation, setInviteRelation] = useState("Family Contributor");
  const [inviteLevel, setInviteLevel] = useState<PermissionLevel>("contributor");
  const [inviteHours, setInviteHours] = useState(168);

  // Contribution composer state
  const [title, setTitle] = useState("");
  const [description, setDescription] = useState("");
  const [categorySlug, setCategorySlug] = useState("family");
  const [eventDate, setEventDate] = useState("");
  const [approxDate, setApproxDate] = useState("");
  const [peopleText, setPeopleText] = useState("");
  const [photoFile, setPhotoFile] = useState<File | null>(null);
  const [photoCaption, setPhotoCaption] = useState("");
  const [voiceFile, setVoiceFile] = useState<File | null>(null);
  const [voiceTitle, setVoiceTitle] = useState("");
  const [voiceTranscript, setVoiceTranscript] = useState("");
  const [pendingMedia, setPendingMedia] = useState<PendingContributionMedia | null>(null);
  const photoInputRef = useRef<HTMLInputElement>(null);
  const voiceInputRef = useRef<HTMLInputElement>(null);
  const [submitting, setSubmitting] = useState(false);

  // Per-item review note state
  const [reviewNotesById, setReviewNotesById] = useState<Record<string, string>>({});

  const loadAll = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [invitesRes, cats] = await Promise.all([
        listMyInvitations(),
        listMemoryCategories(),
      ]);
      setMyInvites(invitesRes);
      setCategories(cats);
      if (activePatient && user?.role !== "patient") {
        const dash = await fetchCaregiverDashboard(activePatient.id);
        setDashboard(dash);
      } else {
        setDashboard(null);
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load caregiver network.");
    } finally {
      setLoading(false);
    }
  }, [activePatient, user?.role]);

  useEffect(() => {
    void loadAll();
  }, [loadAll]);

  const handleAcceptInvite = async (invitationId: string) => {
    setError(null);
    setNotice(null);
    try {
      await acceptInvitation(invitationId);
      setNotice("Invitation accepted. Patient access has been activated.");
      await loadAll();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Unable to accept invitation.");
    }
  };

  const handleRejectInvite = async (invitationId: string) => {
    setError(null);
    setNotice(null);
    try {
      await rejectInvitation(invitationId);
      setNotice("Invitation declined.");
      await loadAll();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Unable to decline invitation.");
    }
  };

  const handleCreateInvitation = async (event: FormEvent) => {
    event.preventDefault();
    if (!activePatient) return;
    setError(null);
    setNotice(null);
    try {
      await createPatientInvitation(activePatient.id, {
        invitee_email: inviteEmail,
        invitee_name: inviteName || null,
        relationship_label: inviteRelation,
        permission_level: inviteLevel,
        can_manage_memories: inviteLevel !== "viewer",
        can_manage_consents: inviteLevel === "primary",
        expires_in_hours: inviteHours,
      });
      setInviteEmail("");
      setInviteName("");
      setNotice("Caregiver invitation created.");
      await loadAll();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to send invitation.");
    }
  };

  const handlePhotoSelection = (file: File | null) => {
    if (!file) return;
    try {
      setPhotoFile(
        prepareMediaFile(
          file,
          PHOTO_MIME_BY_EXTENSION,
          new Set(Object.values(PHOTO_MIME_BY_EXTENSION)),
          "Photo",
        ),
      );
      setError(null);
    } catch (err) {
      setPhotoFile(null);
      if (photoInputRef.current) photoInputRef.current.value = "";
      setError(err instanceof Error ? err.message : "Choose a supported photo file.");
    }
  };

  const handleVoiceSelection = (file: File | null) => {
    if (!file) return;
    try {
      setVoiceFile(
        prepareMediaFile(file, AUDIO_MIME_BY_EXTENSION, ALLOWED_AUDIO_MIME_TYPES, "Voice message"),
      );
      setError(null);
    } catch (err) {
      setVoiceFile(null);
      if (voiceInputRef.current) voiceInputRef.current.value = "";
      setError(err instanceof Error ? err.message : "Choose a supported audio file.");
    }
  };

  const handleCreateContribution = async (submitImmediately: boolean) => {
    if (!activePatient) return;
    if (!pendingMedia && (!title.trim() || !description.trim())) {
      setError("Add a memory title and description before saving or uploading its selected files.");
      return;
    }
    setSubmitting(true);
    setError(null);
    setNotice(null);
    try {
      let upload = pendingMedia;
      if (!upload) {
        const created = await createContribution(activePatient.id, {
          title: title.trim(),
          description: description.trim(),
          category_slug: categorySlug,
          event_date: eventDate || null,
          approximate_date_label: approxDate.trim() || null,
          related_people_names: peopleText
            .split(",")
            .map((person) => person.trim())
            .filter(Boolean),
          submit_immediately: submitImmediately,
        });
        upload = {
          patientId: activePatient.id,
          memoryId: created.id,
          submitImmediately,
          photoUploaded: !photoFile,
          voiceUploaded: !voiceFile,
        };
        if (photoFile || voiceFile) setPendingMedia(upload);
      }

      if (upload.patientId !== activePatient.id) {
        throw new Error("Switch back to the patient workspace where this contribution was created to retry its files.");
      }

      const uploadErrors: string[] = [];
      if (photoFile && !upload.photoUploaded) {
        try {
          await uploadMemoryPhotograph(activePatient.id, photoFile, {
            memory_id: upload.memoryId,
            caption: photoCaption.trim() || undefined,
          });
          upload = { ...upload, photoUploaded: true };
          setPendingMedia(upload);
        } catch (err) {
          uploadErrors.push(`Photo upload failed: ${err instanceof Error ? err.message : "Please try again."}`);
        }
      }
      if (voiceFile && !upload.voiceUploaded) {
        try {
          await uploadVoiceMessage(activePatient.id, {
            file: voiceFile,
            title: voiceTitle.trim() || `Voice Note: ${title.trim() || "Family memory"}`,
            transcript: voiceTranscript.trim() || undefined,
            memoryId: upload.memoryId,
          });
          upload = { ...upload, voiceUploaded: true };
          setPendingMedia(upload);
        } catch (err) {
          uploadErrors.push(`Voice message upload failed: ${err instanceof Error ? err.message : "Please try again."}`);
        }
      }

      if (uploadErrors.length > 0) {
        setQueueTab(upload.submitImmediately ? "pending" : "draft");
        await loadAll();
        setNotice("The contribution was created. Retry the failed file upload below; successful files will not be uploaded twice.");
        setError(uploadErrors.join(" "));
        return;
      }

      setPendingMedia(null);
      setTitle("");
      setDescription("");
      setEventDate("");
      setApproxDate("");
      setPeopleText("");
      setPhotoFile(null);
      setPhotoCaption("");
      setVoiceFile(null);
      setVoiceTitle("");
      setVoiceTranscript("");
      if (photoInputRef.current) photoInputRef.current.value = "";
      if (voiceInputRef.current) voiceInputRef.current.value = "";
      setQueueTab(upload.submitImmediately ? "pending" : "draft");
      setNotice(
        upload.submitImmediately
          ? "Contribution and selected files submitted for caregiver review."
          : "Contribution and selected files saved as a draft.",
      );
      await loadAll();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Unable to save contribution.");
    } finally {
      setSubmitting(false);
    }
  };

  const canReviewContributions = Boolean(
    user?.role === "administrator" ||
      (dashboard &&
        activePatient &&
        dashboard.patient_id === activePatient.id &&
        dashboard.caregivers.some(
          (relationship) =>
            relationship.caregiver_user_id === user?.id &&
            relationship.status === "active" &&
            relationship.permission_level !== "viewer",
        )),
  );

  const handleStageAction = async (
    item: ContributionItem,
    action: "submit" | "begin_review" | "approve" | "reject",
  ) => {
    if (!activePatient) return;
    if (action !== "submit" && !canReviewContributions) {
      const message = "Only an active caregiver can review contributions.";
      setError(message);
      setReviewFeedback({ kind: "error", message });
      return;
    }
    setError(null);
    setNotice(null);
    setReviewFeedback(null);
    const noteText = reviewNotesById[item.id]?.trim() || null;
    try {
      if (action === "submit") {
        await submitContribution(activePatient.id, item.id);
      } else if (action === "begin_review") {
        await beginContributionReview(activePatient.id, item.id);
      } else if (action === "approve") {
        await reviewContribution(activePatient.id, item.id, {
          decision: "approved",
          review_notes: noteText,
        });
      } else {
        await reviewContribution(activePatient.id, item.id, {
          decision: "rejected",
          review_notes: noteText,
          rejection_reason: noteText || "Rejected during caregiver review",
        });
      }
      const successMessage =
        action === "submit"
          ? `Submitted "${item.title}" for caregiver review.`
          : action === "begin_review"
            ? `Marked "${item.title}" as Pending Review.`
            : action === "approve"
              ? `Approved "${item.title}" for Memory Lane & AI Companion.`
              : `Rejected "${item.title}".`;
      setReviewFeedback({ kind: "success", message: successMessage });
      await loadAll();
    } catch (err) {
      const message = err instanceof Error ? err.message : "Failed to update contribution workflow.";
      setError(message);
      setReviewFeedback({ kind: "error", message });
    }
  };

  const handlePermissionTierChange = async (
    rel: CaregiverRelationship,
    level: PermissionLevel,
  ) => {
    if (!activePatient) return;
    setError(null);
    try {
      await updateCaregiverRelationship(activePatient.id, rel.id, {
        permission_level: level,
        can_manage_memories: level !== "viewer",
      });
      await loadAll();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to update caregiver role.");
    }
  };

  const handleRevokeCaregiver = async (relId: string) => {
    if (!activePatient) return;
    setError(null);
    try {
      await revokeCaregiverAccess(activePatient.id, relId);
      setNotice("Caregiver access revoked immediately.");
      await loadAll();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to revoke caregiver.");
    }
  };

  const pendingIncoming = myInvites.filter((i) => i.status === "pending");

  const activeQueueItems: ContributionItem[] = dashboard
    ? queueTab === "draft"
      ? dashboard.draft_submissions
      : queueTab === "approved"
        ? dashboard.approved_submissions
        : queueTab === "rejected"
          ? dashboard.rejected_submissions
          : dashboard.pending_submissions
    : [];

  return (
    <div className="space-y-8">
      <section className="rounded-3xl border border-violet-400/25 bg-gradient-to-br from-navy-900 via-navy-850 to-navy-900 p-6 sm:p-8">
        <div className="flex flex-wrap items-center justify-between gap-4">
          <div>
            <p className="text-xs font-semibold uppercase tracking-widest text-violet-300">
              Caregiver Contribution Network
            </p>
            <h2 className="mt-1 text-2xl font-bold text-white sm:text-3xl">
              {activePatient
                ? `${activePatient.display_name} — Family Contributions & Review`
                : "Caregiver Network & Pending Invitations"}
            </h2>
            <p className="mt-1 text-sm text-slate-300">
              Draft → Submitted → Pending Review → Approved / Rejected. Only approved memories reach
              patient AI conversations.
            </p>
          </div>
          <button
            type="button"
            onClick={() => void loadAll()}
            disabled={loading}
            className="inline-flex min-h-11 items-center gap-2 rounded-xl border border-navy-700 bg-navy-900/80 px-4 py-2 text-sm font-semibold text-slate-200 transition hover:border-violet-400/50 hover:text-white"
          >
            <RefreshCw className={`h-4 w-4 ${loading ? "animate-spin" : ""}`} aria-hidden="true" />
            <span>Refresh</span>
          </button>
        </div>

        {error && (
          <div
            role="alert"
            className="mt-4 rounded-2xl border border-rose-400/40 bg-rose-500/15 px-5 py-3 text-sm text-rose-100"
          >
            {error}
          </div>
        )}
        {notice && (
          <div className="mt-4 rounded-2xl border border-emerald-400/40 bg-emerald-500/15 px-5 py-3 text-sm text-emerald-100">
            {notice}
          </div>
        )}
      </section>

      {/* Pending Incoming Invitations for the Signed-In Caregiver */}
      {pendingIncoming.length > 0 && (
        <section className="rounded-3xl border border-violet-400/40 bg-navy-850/90 p-6">
          <h3 className="inline-flex items-center gap-2 text-lg font-bold text-white">
            <MailPlus className="h-5 w-5 text-violet-300" aria-hidden="true" />
            <span>Invitations Waiting for Your Response ({pendingIncoming.length})</span>
          </h3>
          <div className="mt-4 grid gap-4 md:grid-cols-2">
            {pendingIncoming.map((inv) => (
              <div
                key={inv.id}
                className="flex flex-col justify-between gap-4 rounded-2xl border border-navy-700 bg-navy-950/75 p-4"
              >
                <div>
                  <p className="text-base font-bold text-white">
                    {inv.patient_name || "Patient Circle"} — {inv.relationship_label}
                  </p>
                  <p className="mt-1 text-xs text-slate-300">
                    Role: <strong className="text-violet-200">{inv.permission_level}</strong> ·
                    Invited by {inv.invited_by_name || "Primary Caregiver"}
                  </p>
                  <p className="mt-1 text-xs text-slate-400">
                    Expires: {new Date(inv.expires_at).toLocaleString()}
                  </p>
                </div>
                <div className="flex flex-wrap gap-2">
                  <button
                    type="button"
                    onClick={() => void handleAcceptInvite(inv.id)}
                    className="inline-flex min-h-10 items-center gap-1.5 rounded-xl bg-emerald-600 px-4 py-2 text-sm font-semibold text-white hover:bg-emerald-500"
                  >
                    <UserCheck className="h-4 w-4" aria-hidden="true" />
                    <span>Accept</span>
                  </button>
                  <button
                    type="button"
                    onClick={() => void handleRejectInvite(inv.id)}
                    className="inline-flex min-h-10 items-center gap-1.5 rounded-xl border border-rose-400/40 bg-rose-500/15 px-4 py-2 text-sm font-semibold text-rose-100 hover:bg-rose-500/30"
                  >
                    <UserX className="h-4 w-4" aria-hidden="true" />
                    <span>Reject</span>
                  </button>
                </div>
              </div>
            ))}
          </div>
        </section>
      )}

      {!activePatient || user?.role === "patient" ? (
        <section className="rounded-3xl border border-navy-700/80 bg-navy-850/90 p-8 text-center text-slate-300">
          {user?.role === "patient"
            ? "Caregiver contribution management is only available in Caregiver Mode."
            : "Select an active patient on the Patients tab to contribute memories and review submissions."}
        </section>
      ) : (
        <>
          {/* Contribution Composer */}
          <section className="rounded-3xl border border-navy-700/80 bg-navy-900/80 p-6">
            <h3 className="inline-flex items-center gap-2 text-xl font-bold text-white">
              <FilePlus2 className="h-5 w-5 text-violet-300" aria-hidden="true" />
              <span>Submit a Family Memory Contribution</span>
            </h3>
            <div className="mt-5 grid gap-4 md:grid-cols-2">
              <label className="block space-y-1.5">
                <span className="text-xs font-semibold uppercase tracking-wider text-slate-300">
                  Memory title <span className="text-rose-300">(required)</span>
                </span>
                <input
                  type="text"
                  value={title}
                  onChange={(e) => setTitle(e.target.value)}
                  placeholder="e.g., Sunday tea in the garden"
                  aria-required="true"
                  className="min-h-11 w-full rounded-xl border border-navy-700 bg-navy-950/90 px-4 py-2 text-sm text-white placeholder:text-slate-400"
                />
              </label>
              <select
                value={categorySlug}
                onChange={(e) => setCategorySlug(e.target.value)}
                className="min-h-11 rounded-xl border border-navy-700 bg-navy-950/90 px-4 py-2 text-sm text-white"
              >
                {categories.map((cat) => (
                  <option key={cat.id} value={cat.slug}>
                    {cat.name}
                  </option>
                ))}
              </select>
              <label className="block space-y-1.5 md:col-span-2">
                <span className="text-xs font-semibold uppercase tracking-wider text-slate-300">
                  Memory description <span className="text-rose-300">(required)</span>
                </span>
                <textarea
                  value={description}
                  onChange={(e) => setDescription(e.target.value)}
                  rows={3}
                  placeholder="Describe the memory and factual event details..."
                  aria-required="true"
                  className="w-full rounded-xl border border-navy-700 bg-navy-950/90 px-4 py-2.5 text-sm text-white placeholder:text-slate-400"
                />
              </label>
              <input
                type="date"
                value={eventDate}
                onChange={(e) => setEventDate(e.target.value)}
                className="min-h-11 rounded-xl border border-navy-700 bg-navy-950/90 px-4 py-2 text-sm text-white"
              />
              <input
                type="text"
                value={approxDate}
                onChange={(e) => setApproxDate(e.target.value)}
                placeholder="Approximate date label (e.g., Summer 2019)"
                className="min-h-11 rounded-xl border border-navy-700 bg-navy-950/90 px-4 py-2 text-sm text-white placeholder:text-slate-400"
              />
              <input
                type="text"
                value={peopleText}
                onChange={(e) => setPeopleText(e.target.value)}
                placeholder="People involved (comma-separated, e.g., Rahul, Meera)"
                className="min-h-11 rounded-xl border border-navy-700 bg-navy-950/90 px-4 py-2 text-sm text-white placeholder:text-slate-400 md:col-span-2"
              />

              <div className="space-y-2 rounded-2xl border border-navy-800 bg-navy-950/60 p-4">
                <label htmlFor="contribution-photo" className="block text-xs font-semibold uppercase tracking-wider text-violet-200">
                  Optional Photograph & Caption
                </label>
                <input
                  ref={photoInputRef}
                  id="contribution-photo"
                  type="file"
                  accept="image/jpeg,image/png,image/webp,.jpg,.jpeg,.png,.webp"
                  disabled={submitting || Boolean(pendingMedia)}
                  onChange={(e) => handlePhotoSelection(e.currentTarget.files?.[0] ?? null)}
                  className="peer sr-only"
                />
                <label
                  htmlFor="contribution-photo"
                  aria-disabled={submitting || Boolean(pendingMedia)}
                  className={`inline-flex min-h-11 items-center gap-2 rounded-xl border px-4 py-2 text-sm font-semibold transition peer-focus:ring-2 peer-focus:ring-violet-400 ${submitting || pendingMedia ? "cursor-not-allowed border-navy-700 text-slate-500" : "cursor-pointer border-violet-400/40 bg-violet-500/10 text-violet-100 hover:bg-violet-500/20"}`}
                >
                  <Upload className="h-4 w-4" aria-hidden="true" />
                  Choose a photo
                </label>
                <p className="text-xs leading-relaxed text-slate-400">
                  JPEG, PNG, or WebP · up to 10 MB. The photo uploads with the contribution when you save or submit it.
                </p>
                {photoFile && (
                  <p role="status" className="break-all text-xs font-medium text-emerald-300">
                    {pendingMedia?.photoUploaded ? "Photo attached: " : "Selected: "}
                    {photoFile.name} ({formatFileSize(photoFile.size)})
                  </p>
                )}
                <input
                  type="text"
                  value={photoCaption}
                  onChange={(e) => setPhotoCaption(e.target.value)}
                  placeholder="Photo caption"
                  className="min-h-10 w-full rounded-xl border border-navy-700 bg-navy-900 px-3 py-1.5 text-xs text-white"
                />
              </div>

              <div className="space-y-2 rounded-2xl border border-navy-800 bg-navy-950/60 p-4">
                <label htmlFor="contribution-voice" className="inline-flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wider text-violet-200">
                  <Mic className="h-3.5 w-3.5" aria-hidden="true" />
                  <span>Optional Voluntary Voice Message</span>
                </label>
                <input
                  ref={voiceInputRef}
                  id="contribution-voice"
                  type="file"
                  accept="audio/webm,video/webm,audio/wav,audio/x-wav,audio/wave,audio/mpeg,audio/mp3,audio/mp4,audio/m4a,audio/x-m4a,audio/ogg,.webm,.wav,.mp3,.m4a,.ogg"
                  disabled={submitting || Boolean(pendingMedia)}
                  onChange={(e) => handleVoiceSelection(e.currentTarget.files?.[0] ?? null)}
                  className="peer sr-only"
                />
                <label
                  htmlFor="contribution-voice"
                  aria-disabled={submitting || Boolean(pendingMedia)}
                  className={`inline-flex min-h-11 items-center gap-2 rounded-xl border px-4 py-2 text-sm font-semibold transition peer-focus:ring-2 peer-focus:ring-violet-400 ${submitting || pendingMedia ? "cursor-not-allowed border-navy-700 text-slate-500" : "cursor-pointer border-violet-400/40 bg-violet-500/10 text-violet-100 hover:bg-violet-500/20"}`}
                >
                  <Upload className="h-4 w-4" aria-hidden="true" />
                  Choose an audio file
                </label>
                <p className="text-xs leading-relaxed text-slate-400">
                  WebM, WAV, MP3, M4A, or OGG · up to 10 MB. The recording uploads with the contribution when you save or submit it.
                </p>
                {voiceFile && (
                  <p role="status" className="break-all text-xs font-medium text-emerald-300">
                    {pendingMedia?.voiceUploaded ? "Voice message attached: " : "Selected: "}
                    {voiceFile.name} ({formatFileSize(voiceFile.size)})
                  </p>
                )}
                <input
                  type="text"
                  value={voiceTitle}
                  onChange={(e) => setVoiceTitle(e.target.value)}
                  placeholder="Voice message title"
                  className="min-h-10 w-full rounded-xl border border-navy-700 bg-navy-900 px-3 py-1.5 text-xs text-white"
                />
                <input
                  type="text"
                  value={voiceTranscript}
                  onChange={(e) => setVoiceTranscript(e.target.value)}
                  placeholder="Optional transcript"
                  className="min-h-10 w-full rounded-xl border border-navy-700 bg-navy-900 px-3 py-1.5 text-xs text-white"
                />
              </div>
            </div>

            <div className="mt-5 flex flex-wrap gap-3">
              {pendingMedia ? (
                <button
                  type="button"
                  disabled={submitting}
                  onClick={() => void handleCreateContribution(pendingMedia.submitImmediately)}
                  className="inline-flex min-h-11 items-center gap-2 rounded-xl bg-violet-500 px-5 py-2.5 text-sm font-semibold text-white hover:bg-violet-400 disabled:opacity-50"
                >
                  <RefreshCw className={`h-4 w-4 ${submitting ? "animate-spin" : ""}`} aria-hidden="true" />
                  <span>{submitting ? "Retrying uploads..." : "Retry Failed File Uploads"}</span>
                </button>
              ) : (
                <>
                  <button
                    type="button"
                    disabled={submitting}
                    onClick={() => void handleCreateContribution(false)}
                    className="inline-flex min-h-11 items-center gap-2 rounded-xl border border-navy-600 bg-navy-800 px-5 py-2.5 text-sm font-semibold text-white hover:bg-navy-700 disabled:opacity-50"
                  >
                    <Clock className="h-4 w-4" aria-hidden="true" />
                    <span>Save as Draft</span>
                  </button>
                  <button
                    type="button"
                    disabled={submitting}
                    onClick={() => void handleCreateContribution(true)}
                    className="inline-flex min-h-11 items-center gap-2 rounded-xl bg-violet-500 px-5 py-2.5 text-sm font-semibold text-white hover:bg-violet-400 disabled:opacity-50"
                  >
                    <Send className="h-4 w-4" aria-hidden="true" />
                    <span>Submit for Review</span>
                  </button>
                </>
              )}
            </div>
          </section>

          {/* Submissions & Review Workflow Queues */}
          {dashboard && (
            <section className="rounded-3xl border border-navy-700/80 bg-navy-900/80 p-6">
              <div className="flex flex-wrap items-center justify-between gap-4">
                <h3 className="text-xl font-bold text-white">Contribution Review Queues</h3>
                <div className="flex flex-wrap gap-2">
                  {(
                    [
                      { id: "pending", label: `Pending (${dashboard.pending_submissions.length})` },
                      { id: "draft", label: `Drafts (${dashboard.draft_submissions.length})` },
                      { id: "approved", label: `Approved (${dashboard.approved_submissions.length})` },
                      { id: "rejected", label: `Rejected (${dashboard.rejected_submissions.length})` },
                    ] as Array<{ id: QueueTab; label: string }>
                  ).map((tab) => (
                    <button
                      key={tab.id}
                      type="button"
                      onClick={() => setQueueTab(tab.id)}
                      className={`min-h-10 rounded-xl px-4 py-2 text-sm font-semibold transition ${
                        queueTab === tab.id
                          ? "bg-violet-500 text-white"
                          : "border border-navy-700 bg-navy-950/70 text-slate-300 hover:text-white"
                      }`}
                    >
                      {tab.label}
                    </button>
                  ))}
                </div>
              </div>

              {reviewFeedback && (
                <p
                  role={reviewFeedback.kind === "error" ? "alert" : "status"}
                  className={`mt-4 rounded-xl border px-4 py-3 text-sm ${
                    reviewFeedback.kind === "error"
                      ? "border-rose-500/30 bg-rose-950/30 text-rose-200"
                      : "border-emerald-500/30 bg-emerald-950/30 text-emerald-200"
                  }`}
                >
                  {reviewFeedback.message}
                </p>
              )}

              <div className="mt-5 space-y-4">
                {activeQueueItems.length === 0 ? (
                  <p className="rounded-2xl border border-navy-800 bg-navy-950/60 p-6 text-center text-sm text-slate-400">
                    No contributions in this queue yet.
                  </p>
                ) : (
                  activeQueueItems.map((item) => (
                    <article
                      key={item.id}
                      className="space-y-3 rounded-2xl border border-navy-700/80 bg-navy-950/75 p-5"
                    >
                      <div className="flex flex-wrap items-start justify-between gap-3">
                        <div>
                          <div className="flex flex-wrap items-center gap-2">
                            <h4 className="text-lg font-bold text-white">{item.title}</h4>
                            <span className="rounded-full bg-violet-500/20 px-2.5 py-0.5 text-xs font-semibold text-violet-200">
                              {item.workflow_stage.replace("_", " ")}
                            </span>
                            <span className="rounded-full bg-navy-800 px-2.5 py-0.5 text-xs text-slate-300">
                              {item.category_name}
                            </span>
                          </div>
                          <p className="mt-1 text-xs text-slate-400">
                            Contributed by{" "}
                            <strong className="text-slate-200">
                              {item.contributor_name || item.contributor_email || "Caregiver"}
                            </strong>
                            {item.submitted_at &&
                              ` · Submitted ${new Date(item.submitted_at).toLocaleString()}`}
                            {item.reviewed_by_name &&
                              ` · Reviewed by ${item.reviewed_by_name}`}
                          </p>
                        </div>
                      </div>

                      <p className="text-sm leading-relaxed text-slate-200">{item.description}</p>

                      {item.rejection_reason && (
                        <p className="rounded-xl border border-rose-500/30 bg-rose-950/30 px-3 py-2 text-xs text-rose-200">
                          Rejection reason: {item.rejection_reason}
                        </p>
                      )}

                      {item.images.length > 0 && (
                        <div className="grid gap-3 sm:grid-cols-3">
                          {item.images.map((img) => (
                            <AuthorizedImage
                              key={img.id}
                              patientId={activePatient.id}
                              memoryId={item.id}
                              imageId={img.id}
                              alt={img.caption || item.title}
                              className="h-28 w-full rounded-xl object-cover"
                            />
                          ))}
                        </div>
                      )}

                      {item.voice_messages.length > 0 && (
                        <div className="flex flex-wrap gap-2">
                          {item.voice_messages.map((vm) => (
                            <span
                              key={vm.id}
                              className="inline-flex items-center gap-1.5 rounded-full border border-violet-400/35 bg-violet-500/15 px-3 py-1 text-xs text-violet-100"
                            >
                              <Mic className="h-3.5 w-3.5" aria-hidden="true" />
                              {vm.title}
                            </span>
                          ))}
                        </div>
                      )}

                      {(item.workflow_stage === "draft" || item.workflow_stage === "rejected") && (
                        <div className="pt-2">
                          <button
                            type="button"
                            onClick={() => void handleStageAction(item, "submit")}
                            className="inline-flex min-h-10 items-center gap-1.5 rounded-xl bg-violet-500 px-4 py-2 text-sm font-semibold text-white hover:bg-violet-400"
                          >
                            <Send className="h-4 w-4" aria-hidden="true" />
                            <span>Submit for Review</span>
                          </button>
                        </div>
                      )}

                      {(item.workflow_stage === "submitted" ||
                        item.workflow_stage === "pending_review") && (
                        <div className="pt-2">
                          {canReviewContributions && item.contributor_id !== user?.id ? (
                            <div className="flex flex-wrap items-center gap-2">
                              <input
                                type="text"
                                value={reviewNotesById[item.id] || ""}
                                onChange={(e) =>
                                  setReviewNotesById((prev) => ({
                                    ...prev,
                                    [item.id]: e.target.value,
                                  }))
                                }
                                placeholder="Optional review note or rejection reason"
                                className="min-h-10 flex-1 rounded-xl border border-navy-700 bg-navy-900 px-3 py-1.5 text-sm text-white"
                              />
                              {item.workflow_stage === "submitted" && (
                                <button
                                  type="button"
                                  onClick={() => void handleStageAction(item, "begin_review")}
                                  className="min-h-10 rounded-xl border border-amber-400/40 bg-amber-500/15 px-3.5 py-2 text-xs font-semibold text-amber-100 hover:bg-amber-500/30"
                                >
                                  Mark Pending Review
                                </button>
                              )}
                              <button
                                type="button"
                                onClick={() => void handleStageAction(item, "approve")}
                                className="inline-flex min-h-10 items-center gap-1.5 rounded-xl bg-emerald-600 px-4 py-2 text-sm font-semibold text-white hover:bg-emerald-500"
                              >
                                <CheckCircle2 className="h-4 w-4" aria-hidden="true" />
                                <span>Approve</span>
                              </button>
                              <button
                                type="button"
                                onClick={() => void handleStageAction(item, "reject")}
                                className="inline-flex min-h-10 items-center gap-1.5 rounded-xl bg-rose-600 px-4 py-2 text-sm font-semibold text-white hover:bg-rose-500"
                              >
                                <XCircle className="h-4 w-4" aria-hidden="true" />
                                <span>Reject</span>
                              </button>
                            </div>
                          ) : (
                            <p className="rounded-xl border border-navy-800 bg-navy-900/70 px-3 py-2 text-sm text-slate-300">
                              {item.contributor_id === user?.id
                                ? "You cannot review your own contribution. Another caregiver can review it."
                                : "Waiting for an active caregiver to review this contribution."}
                            </p>
                          )}
                        </div>
                      )}
                    </article>
                  ))
                )}
              </div>
            </section>
          )}

          {/* Directory, Caregiver Permissions, Invitations, and Audit Trail */}
          {dashboard && (
            <div className="grid gap-6 lg:grid-cols-2">
              <section className="space-y-5 rounded-3xl border border-navy-700/80 bg-navy-900/80 p-6">
                <h3 className="inline-flex items-center gap-2 text-lg font-bold text-white">
                  <ShieldCheck className="h-5 w-5 text-violet-300" aria-hidden="true" />
                  <span>Caregiver Permissions & Invitations</span>
                </h3>

                <form
                  onSubmit={handleCreateInvitation}
                  className="grid gap-3 rounded-2xl border border-navy-800 bg-navy-950/60 p-4 sm:grid-cols-2"
                >
                  <input
                    type="email"
                    required
                    value={inviteEmail}
                    onChange={(e) => setInviteEmail(e.target.value)}
                    placeholder="Invitee caregiver email"
                    className="min-h-10 rounded-xl border border-navy-700 bg-navy-900 px-3 py-1.5 text-sm text-white"
                  />
                  <input
                    type="text"
                    value={inviteName}
                    onChange={(e) => setInviteName(e.target.value)}
                    placeholder="Invitee name (optional)"
                    className="min-h-10 rounded-xl border border-navy-700 bg-navy-900 px-3 py-1.5 text-sm text-white"
                  />
                  <input
                    type="text"
                    value={inviteRelation}
                    onChange={(e) => setInviteRelation(e.target.value)}
                    placeholder="Relationship label"
                    className="min-h-10 rounded-xl border border-navy-700 bg-navy-900 px-3 py-1.5 text-sm text-white"
                  />
                  <select
                    value={inviteLevel}
                    onChange={(e) => setInviteLevel(e.target.value as PermissionLevel)}
                    className="min-h-10 rounded-xl border border-navy-700 bg-navy-900 px-3 py-1.5 text-sm text-white"
                  >
                    <option value="contributor">Contributor</option>
                    <option value="viewer">Viewer</option>
                    <option value="primary">Primary</option>
                  </select>
                  <input
                    type="number"
                    min={1}
                    max={720}
                    value={inviteHours}
                    onChange={(e) => setInviteHours(Number(e.target.value) || 168)}
                    className="min-h-10 rounded-xl border border-navy-700 bg-navy-900 px-3 py-1.5 text-sm text-white"
                  />
                  <button
                    type="submit"
                    className="inline-flex min-h-10 items-center justify-center gap-1.5 rounded-xl bg-violet-500 px-4 py-2 text-sm font-semibold text-white hover:bg-violet-400"
                  >
                    <MailPlus className="h-4 w-4" aria-hidden="true" />
                    <span>Send Invitation</span>
                  </button>
                </form>

                <div className="space-y-2.5">
                  {dashboard.caregivers.map((cg) => (
                    <div
                      key={cg.id}
                      className="flex flex-wrap items-center justify-between gap-2 rounded-2xl border border-navy-800 bg-navy-950/60 p-3.5"
                    >
                      <div>
                        <p className="text-sm font-bold text-white">
                          {cg.caregiver_name} ({cg.relationship_label})
                        </p>
                        <p className="text-xs text-slate-400">
                          {cg.caregiver_email} · {cg.status}
                        </p>
                      </div>
                      <div className="flex items-center gap-2">
                        <select
                          value={cg.permission_level}
                          onChange={(e) =>
                            void handlePermissionTierChange(cg, e.target.value as PermissionLevel)
                          }
                          className="rounded-lg border border-navy-700 bg-navy-900 px-2.5 py-1 text-xs text-white"
                        >
                          <option value="primary">primary</option>
                          <option value="contributor">contributor</option>
                          <option value="viewer">viewer</option>
                        </select>
                        {cg.status === "active" && cg.caregiver_user_id !== user?.id && (
                          <button
                            type="button"
                            onClick={() => void handleRevokeCaregiver(cg.id)}
                            className="rounded-lg border border-rose-400/40 bg-rose-500/15 px-2.5 py-1 text-xs font-semibold text-rose-100 hover:bg-rose-500/30"
                          >
                            Revoke
                          </button>
                        )}
                      </div>
                    </div>
                  ))}
                </div>

                {dashboard.invitations.length > 0 && (
                  <div className="space-y-2 border-t border-navy-800 pt-3">
                    <p className="text-xs font-bold uppercase tracking-wider text-slate-400">
                      Sent Invitations
                    </p>
                    {dashboard.invitations.map((inv) => (
                      <div
                        key={inv.id}
                        className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-navy-800 bg-navy-950/50 px-3 py-2 text-xs"
                      >
                        <span className="text-slate-200">
                          {inv.invitee_email} · <strong>{inv.status}</strong>
                        </span>
                        {inv.status === "pending" && (
                          <button
                            type="button"
                            onClick={() =>
                              void revokePatientInvitation(activePatient.id, inv.id).then(loadAll)
                            }
                            className="text-rose-300 hover:underline"
                          >
                            Revoke Invite
                          </button>
                        )}
                      </div>
                    ))}
                  </div>
                )}
              </section>

              <section className="space-y-5 rounded-3xl border border-navy-700/80 bg-navy-900/80 p-6">
                <div>
                  <h3 className="inline-flex items-center gap-2 text-lg font-bold text-white">
                    <Users className="h-5 w-5 text-violet-300" aria-hidden="true" />
                    <span>Family Member Directory ({dashboard.family_members.length})</span>
                  </h3>
                  <div className="mt-3 grid gap-2 sm:grid-cols-2">
                    {dashboard.family_members.map((fm) => (
                      <div
                        key={fm.id}
                        className="rounded-xl border border-navy-800 bg-navy-950/60 p-3 text-sm"
                      >
                        <p className="font-bold text-white">{fm.full_name}</p>
                        <p className="text-xs text-violet-200">{fm.relationship_to_patient}</p>
                      </div>
                    ))}
                    {dashboard.family_members.length === 0 && (
                      <p className="text-xs text-slate-400 sm:col-span-2">
                        No family directory profiles added yet.
                      </p>
                    )}
                  </div>
                </div>

                <div className="border-t border-navy-800 pt-4">
                  <h3 className="inline-flex items-center gap-2 text-lg font-bold text-white">
                    <History className="h-5 w-5 text-violet-300" aria-hidden="true" />
                    <span>Contribution & Security Audit Log</span>
                  </h3>
                  <div className="mt-3 max-h-72 space-y-2 overflow-y-auto pr-1">
                    {dashboard.contribution_history.map((log) => (
                      <div
                        key={log.id}
                        className="rounded-xl border border-navy-800 bg-navy-950/60 px-3 py-2 text-xs text-slate-300"
                      >
                        <div className="flex items-center justify-between gap-2">
                          <span className="font-semibold text-violet-200">{log.action}</span>
                          <span className="text-slate-400">
                            {new Date(log.created_at).toLocaleString()}
                          </span>
                        </div>
                        <p className="mt-0.5 text-slate-400">
                          {log.resource_type} · status: {log.status}
                        </p>
                      </div>
                    ))}
                  </div>
                </div>
              </section>
            </div>
          )}
        </>
      )}
    </div>
  );
}
