import { useEffect, useState, type FormEvent } from "react";
import { Check, Copy, KeyRound, LogOut, UserCheck, UserRoundCheck, UserRoundX } from "lucide-react";
import { useAuth } from "../context/AuthContext";
import { updateCurrentUser } from "../services/auth";
import {
  getPatientSharingInfo,
  reviewPatientAccessRequest,
} from "../services/patients";
import { ApiError } from "../services/apiClient";
import type { PatientAccessRequest, PatientSharingInfo } from "../types/api";

export function ProfilePage() {
  const { user, activePatient, refreshUser, refreshPatients, logout } = useAuth();
  const [fullName, setFullName] = useState(user?.full_name ?? "");
  const [relationshipTitle, setRelationshipTitle] = useState(
    user?.caregiver_profile?.relationship_title ?? "",
  );
  const [phoneNumber, setPhoneNumber] = useState(user?.caregiver_profile?.phone_number ?? "");
  const [organization, setOrganization] = useState(user?.caregiver_profile?.organization ?? "");
  const [saving, setSaving] = useState(false);
  const [feedback, setFeedback] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [sharingInfo, setSharingInfo] = useState<PatientSharingInfo | null>(null);
  const [sharingLoading, setSharingLoading] = useState(false);
  const [sharingError, setSharingError] = useState<string | null>(null);
  const [copiedCode, setCopiedCode] = useState(false);
  const [reviewingRequestId, setReviewingRequestId] = useState<string | null>(null);

  useEffect(() => {
    setSharingInfo(null);
    setSharingError(null);
    setCopiedCode(false);
    if (!activePatient) {
      setSharingLoading(false);
      return;
    }

    let active = true;
    setSharingLoading(true);
    setSharingError(null);
    void getPatientSharingInfo(activePatient.id)
      .then((info) => {
        if (active) setSharingInfo(info);
      })
      .catch((err: unknown) => {
        if (!active) return;
        setSharingInfo(null);
        if (!(err instanceof ApiError && err.status === 403)) {
          setSharingError(err instanceof Error ? err.message : "Could not load patient sharing.");
        }
      })
      .finally(() => {
        if (active) setSharingLoading(false);
      });
    return () => {
      active = false;
    };
  }, [activePatient?.id]);

  if (!user) {
    return null;
  }

  const handleSave = async (event: FormEvent) => {
    event.preventDefault();
    setSaving(true);
    setFeedback(null);
    setError(null);
    try {
      await updateCurrentUser({
        full_name: fullName,
        relationship_title: relationshipTitle || undefined,
        phone_number: phoneNumber || undefined,
        organization: organization || undefined,
      });
      await refreshUser();
      setFeedback("Profile updated.");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to update profile.");
    } finally {
      setSaving(false);
    }
  };

  const handleReviewAccessRequest = async (
    request: PatientAccessRequest,
    decision: "approved" | "rejected",
  ) => {
    if (!activePatient) return;
    setReviewingRequestId(request.id);
    setSharingError(null);
    try {
      await reviewPatientAccessRequest(activePatient.id, request.id, decision);
      const updatedInfo = await getPatientSharingInfo(activePatient.id);
      setSharingInfo(updatedInfo);
      if (decision === "approved") {
        setFeedback(`${request.requester_name} now has contributor access.`);
        await refreshPatients();
      } else {
        setFeedback(`Access request from ${request.requester_name} was declined.`);
      }
    } catch (err) {
      setSharingError(err instanceof Error ? err.message : "Could not review this request.");
    } finally {
      setReviewingRequestId(null);
    }
  };

  const handleCopyShareCode = async () => {
    if (!sharingInfo) return;
    setSharingError(null);
    try {
      await navigator.clipboard.writeText(sharingInfo.share_code);
      setCopiedCode(true);
      window.setTimeout(() => setCopiedCode(false), 2000);
    } catch {
      setSharingError("Clipboard access failed. Select and copy the code manually.");
    }
  };

  return (
    <div className="mx-auto max-w-3xl space-y-6">
      <section className="rounded-3xl border border-navy-700/80 bg-navy-850/90 p-7 shadow-xl sm:p-8">
        <div className="flex flex-wrap items-center justify-between gap-4 border-b border-navy-700/70 pb-5">
          <div className="flex items-center gap-3.5">
            <div className="flex h-12 w-12 items-center justify-center rounded-2xl bg-violet-500/20 text-violet-300 ring-1 ring-violet-400/35">
              <UserCheck className="h-6 w-6" aria-hidden="true" />
            </div>
            <div>
              <h2 className="text-2xl font-bold text-white">{user.full_name}</h2>
              <p className="text-sm text-slate-300">
                {user.email} ·{" "}
                <span className="font-semibold capitalize text-violet-200">{user.role}</span>
              </p>
            </div>
          </div>

          <button
            type="button"
            onClick={() => void logout()}
            className="inline-flex min-h-11 items-center gap-2 rounded-xl border border-navy-700 bg-navy-900 px-4 py-2 text-sm font-semibold text-slate-200 hover:border-rose-400/50 hover:text-rose-200"
          >
            <LogOut className="h-4 w-4" aria-hidden="true" />
            Sign Out
          </button>
        </div>

        {feedback && (
          <div className="mt-5 rounded-xl border border-emerald-400/40 bg-emerald-500/15 px-4 py-3 text-sm text-emerald-100">
            {feedback}
          </div>
        )}
        {error && (
          <div className="mt-5 rounded-xl border border-rose-400/40 bg-rose-500/15 px-4 py-3 text-sm text-rose-100">
            {error}
          </div>
        )}

        <form onSubmit={(e) => void handleSave(e)} className="mt-6 space-y-5">
          <label className="block space-y-2">
            <span className="text-sm font-medium text-slate-200">Full Name</span>
            <input
              type="text"
              required
              minLength={2}
              value={fullName}
              onChange={(e) => setFullName(e.target.value)}
              className="min-h-12 w-full rounded-xl border border-navy-700 bg-navy-950 px-4 text-base text-white focus:border-violet-400 focus:outline-none"
            />
          </label>

          {user.caregiver_profile && (
            <div className="grid gap-5 sm:grid-cols-2">
              <label className="block space-y-2">
                <span className="text-sm font-medium text-slate-200">Relationship Title</span>
                <input
                  type="text"
                  value={relationshipTitle}
                  onChange={(e) => setRelationshipTitle(e.target.value)}
                  className="min-h-12 w-full rounded-xl border border-navy-700 bg-navy-950 px-4 text-base text-white focus:border-violet-400 focus:outline-none"
                />
              </label>

              <label className="block space-y-2">
                <span className="text-sm font-medium text-slate-200">Phone Number</span>
                <input
                  type="text"
                  value={phoneNumber}
                  onChange={(e) => setPhoneNumber(e.target.value)}
                  className="min-h-12 w-full rounded-xl border border-navy-700 bg-navy-950 px-4 text-base text-white focus:border-violet-400 focus:outline-none"
                />
              </label>

              <label className="block space-y-2 sm:col-span-2">
                <span className="text-sm font-medium text-slate-200">Organization / Care Team</span>
                <input
                  type="text"
                  value={organization}
                  onChange={(e) => setOrganization(e.target.value)}
                  className="min-h-12 w-full rounded-xl border border-navy-700 bg-navy-950 px-4 text-base text-white focus:border-violet-400 focus:outline-none"
                />
              </label>
            </div>
          )}

          <button
            type="submit"
            disabled={saving}
            className="min-h-12 rounded-xl bg-violet-500 px-6 py-3 text-base font-semibold text-white transition hover:bg-violet-400 disabled:opacity-60"
          >
            {saving ? "Saving..." : "Save Profile"}
          </button>
        </form>
      </section>

      {sharingLoading && (
        <p className="rounded-2xl bg-sky-50 px-5 py-4 text-sm text-sky-900">
          Loading patient sharing information...
        </p>
      )}
      {sharingError && (
        <p role="alert" className="rounded-2xl bg-rose-50 px-5 py-4 text-sm text-rose-800">
          {sharingError}
        </p>
      )}
      {sharingInfo && (
        <section className="space-y-6 rounded-3xl border border-sky-200 bg-white p-7 shadow-sm sm:p-8">
          <div className="flex items-start gap-3">
            <div className="flex h-12 w-12 shrink-0 items-center justify-center rounded-2xl bg-sky-50 text-sky-800">
              <KeyRound className="h-6 w-6" aria-hidden="true" />
            </div>
            <div>
              <h2 className="text-xl font-bold text-slate-900">
                Permanent family code for {sharingInfo.patient_name}
              </h2>
              <p className="mt-1 text-sm leading-relaxed text-slate-600">
                Share this code with family members so they can request contributor access. It does
                not give access by itself; you or a primary caregiver must approve each request.
              </p>
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-3">
            <code className="rounded-xl border border-sky-200 bg-sky-50 px-4 py-3 font-mono text-lg font-bold tracking-wider text-sky-900">
              {sharingInfo.share_code}
            </code>
            <button
              type="button"
              onClick={() => void handleCopyShareCode()}
              className="inline-flex min-h-11 items-center gap-2 rounded-xl bg-sky-700 px-4 py-2 text-sm font-semibold text-white hover:bg-sky-800"
            >
              {copiedCode ? (
                <Check className="h-4 w-4" aria-hidden="true" />
              ) : (
                <Copy className="h-4 w-4" aria-hidden="true" />
              )}
              {copiedCode ? "Copied" : "Copy code"}
            </button>
          </div>

          <div className="border-t border-slate-200 pt-5">
            <h3 className="inline-flex items-center gap-2 text-lg font-semibold text-slate-900">
              <UserCheck className="h-5 w-5 text-sky-700" aria-hidden="true" />
              Family access requests
            </h3>
            {sharingInfo.access_requests.filter((request) => request.status === "pending").length ===
            0 ? (
              <p className="mt-3 rounded-xl bg-slate-50 px-4 py-3 text-sm text-slate-600">
                No pending access requests.
              </p>
            ) : (
              <div className="mt-4 space-y-3">
                {sharingInfo.access_requests
                  .filter((request) => request.status === "pending")
                  .map((request) => (
                    <div
                      key={request.id}
                      className="flex flex-wrap items-center justify-between gap-4 rounded-2xl border border-sky-100 bg-sky-50/60 p-4"
                    >
                      <div>
                        <p className="font-semibold text-slate-900">{request.requester_name}</p>
                        <p className="text-sm text-slate-600">
                          {request.requester_email} · {request.relationship_label}
                        </p>
                      </div>
                      <div className="flex gap-2">
                        <button
                          type="button"
                          disabled={reviewingRequestId === request.id}
                          onClick={() => void handleReviewAccessRequest(request, "approved")}
                          className="inline-flex min-h-10 items-center gap-1.5 rounded-xl bg-sky-700 px-3.5 py-2 text-sm font-semibold text-white hover:bg-sky-800 disabled:opacity-60"
                        >
                          <UserRoundCheck className="h-4 w-4" aria-hidden="true" />
                          Approve
                        </button>
                        <button
                          type="button"
                          disabled={reviewingRequestId === request.id}
                          onClick={() => void handleReviewAccessRequest(request, "rejected")}
                          className="inline-flex min-h-10 items-center gap-1.5 rounded-xl border border-rose-200 bg-white px-3.5 py-2 text-sm font-semibold text-rose-800 hover:bg-rose-50 disabled:opacity-60"
                        >
                          <UserRoundX className="h-4 w-4" aria-hidden="true" />
                          Decline
                        </button>
                      </div>
                    </div>
                  ))}
              </div>
            )}
          </div>
        </section>
      )}
    </div>
  );
}
