import { useEffect, useState, type FormEvent } from "react";
import {
  CheckCircle2,
  KeyRound,
  Link2,
  PlusCircle,
  RefreshCw,
  Users,
} from "lucide-react";
import { useAuth } from "../context/AuthContext";
import {
  createPatient,
  createPatientAccessRequest,
  linkPatientUser,
  listMyPatientAccessRequests,
} from "../services/patients";
import type { PatientAccessRequest } from "../types/api";

interface PatientSelectionPageProps {
  onSelectPatient: () => void;
}

export function PatientSelectionPage({ onSelectPatient }: PatientSelectionPageProps) {
  const { user, patients, activePatient, setActivePatientId, refreshPatients } = useAuth();
  const [displayName, setDisplayName] = useState("");
  const [preferredName, setPreferredName] = useState("");
  const [relationshipLabel, setRelationshipLabel] = useState("Primary Caregiver");
  const [patientUserEmail, setPatientUserEmail] = useState("");
  const [notes, setNotes] = useState("");
  const [creating, setCreating] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [shareCode, setShareCode] = useState("");
  const [joinRelationship, setJoinRelationship] = useState("");
  const [joining, setJoining] = useState(false);
  const [joinError, setJoinError] = useState<string | null>(null);
  const [joinNotice, setJoinNotice] = useState<string | null>(null);
  const [accessRequests, setAccessRequests] = useState<PatientAccessRequest[]>([]);
  const [accessRequestsError, setAccessRequestsError] = useState<string | null>(null);

  // Per-patient link-user state
  const [linkingPatientId, setLinkingPatientId] = useState<string | null>(null);
  const [linkEmail, setLinkEmail] = useState("");
  const [linkError, setLinkError] = useState<string | null>(null);
  const [linkSuccess, setLinkSuccess] = useState<string | null>(null);
  const [linking, setLinking] = useState(false);

  const canCreatePatient = user?.role === "caregiver" || user?.role === "administrator";
  const canRequestPatientAccess = user?.role === "caregiver";

  useEffect(() => {
    if (!canRequestPatientAccess) return;
    let active = true;
    void listMyPatientAccessRequests()
      .then(async (requests) => {
        if (!active) return;
        setAccessRequests(requests);
        if (requests.some((request) => request.status === "approved")) {
          await refreshPatients();
        }
      })
      .catch((err: unknown) => {
        if (active) {
          setAccessRequestsError(
            err instanceof Error ? err.message : "Could not load your patient access requests.",
          );
        }
      });
    return () => {
      active = false;
    };
  }, [canRequestPatientAccess, refreshPatients]);

  const handleCreate = async (event: FormEvent) => {
    event.preventDefault();
    setCreating(true);
    setError(null);
    try {
      const created = await createPatient({
        display_name: displayName,
        preferred_name: preferredName.trim() || undefined,
        relationship_label: relationshipLabel.trim() || "Primary Caregiver",
        notes: notes.trim() || undefined,
        patient_user_email: patientUserEmail.trim() || undefined,
      });
      await refreshPatients();
      setActivePatientId(created.id);
      setDisplayName("");
      setPreferredName("");
      setNotes("");
      setPatientUserEmail("");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to create patient profile.");
    } finally {
      setCreating(false);
    }
  };

  const handleLinkUser = async (patientId: string, e: FormEvent) => {
    e.preventDefault();
    setLinking(true);
    setLinkError(null);
    setLinkSuccess(null);
    try {
      await linkPatientUser(patientId, linkEmail.trim());
      await refreshPatients();
      setLinkSuccess("Patient account linked successfully.");
      setLinkEmail("");
      setTimeout(() => {
        setLinkingPatientId(null);
        setLinkSuccess(null);
      }, 2000);
    } catch (err) {
      setLinkError(err instanceof Error ? err.message : "Failed to link patient account.");
    } finally {
      setLinking(false);
    }
  };

  const handleJoinPatient = async (event: FormEvent) => {
    event.preventDefault();
    setJoining(true);
    setJoinError(null);
    setJoinNotice(null);
    try {
      const request = await createPatientAccessRequest({
        share_code: shareCode.trim(),
        relationship_label: joinRelationship.trim() || "Family Contributor",
      });
      setJoinNotice(
        `Access request for ${request.patient_name} is ${request.status}. The patient or primary caregiver must approve it.`,
      );
      setShareCode("");
      const requests = await listMyPatientAccessRequests();
      setAccessRequests(requests);
    } catch (err) {
      setJoinError(err instanceof Error ? err.message : "Could not request patient access.");
    } finally {
      setJoining(false);
    }
  };

  return (
    <div className="space-y-8">
      <section className="rounded-3xl border border-navy-700/80 bg-navy-850/90 p-7 shadow-xl sm:p-8">
        <div className="mb-6 flex items-center gap-3.5">
          <div className="flex h-12 w-12 items-center justify-center rounded-2xl bg-violet-500/20 text-violet-300 ring-1 ring-violet-400/35">
            <Users className="h-6 w-6" aria-hidden="true" />
          </div>
          <div>
            <h2 className="text-2xl font-bold text-white">
              {canCreatePatient ? "Caregiver Dashboard — Patient Workspaces" : "Patient Selection"}
            </h2>
            <p className="text-sm text-slate-300">
              Choose an authorized patient workspace. Every memory, image, and search is strictly
              isolated per patient.
            </p>
          </div>
        </div>

        {patients.length === 0 ? (
          <div className="rounded-2xl border border-navy-700 bg-navy-900/80 p-6 text-slate-300">
            No patient profiles are currently linked to your account.
            {canCreatePatient
              ? " Create a patient profile below to begin."
              : " Ask a primary caregiver to link your account using your registered email."}
          </div>
        ) : (
          <div className="grid gap-4 md:grid-cols-2">
            {patients.map((patient) => {
              const isSelected = activePatient?.id === patient.id;
              return (
                <div key={patient.id} className="space-y-2">
                  <button
                    type="button"
                    onClick={() => {
                      setActivePatientId(patient.id);
                      onSelectPatient();
                    }}
                    className={`flex min-h-28 w-full flex-col justify-between rounded-2xl border p-5 text-left transition ${
                      isSelected
                        ? "border-violet-400 bg-violet-500/15 shadow-lg shadow-violet-950/30"
                        : "border-navy-700 bg-navy-900/90 hover:border-violet-400/50"
                    }`}
                  >
                    <div className="flex items-start justify-between gap-3">
                      <div>
                        <h3 className="text-lg font-semibold text-white">{patient.display_name}</h3>
                        {patient.preferred_name && (
                          <p className="text-sm text-violet-200">
                            Preferred name: {patient.preferred_name}
                          </p>
                        )}
                        {!patient.user_id && canCreatePatient && (
                          <p className="mt-1 text-xs text-amber-400/80">No patient account linked</p>
                        )}
                      </div>
                      {isSelected && (
                        <span className="inline-flex items-center gap-1.5 rounded-full bg-violet-500 px-3 py-1 text-xs font-semibold text-white">
                          <CheckCircle2 className="h-3.5 w-3.5" aria-hidden="true" />
                          Active
                        </span>
                      )}
                    </div>
                    {patient.notes && (
                      <p className="mt-3 line-clamp-2 text-xs text-slate-300">{patient.notes}</p>
                    )}
                  </button>

                  {/* Per-patient link-user panel (caregiver only, patient not yet linked) */}
                  {canCreatePatient && !patient.user_id && (
                    <div className="rounded-xl border border-amber-500/25 bg-amber-500/5 px-4 py-3">
                      {linkingPatientId === patient.id ? (
                        <form onSubmit={(e) => void handleLinkUser(patient.id, e)} className="flex flex-col gap-2">
                          <p className="text-xs font-medium text-amber-300">Link patient's registered email:</p>
                          {linkError && (
                            <p className="text-xs text-rose-300">{linkError}</p>
                          )}
                          {linkSuccess && (
                            <p className="text-xs text-emerald-300">{linkSuccess}</p>
                          )}
                          <div className="flex gap-2">
                            <input
                              type="email"
                              required
                              value={linkEmail}
                              onChange={(e) => setLinkEmail(e.target.value)}
                              placeholder="patient@example.com"
                              className="flex-1 min-h-9 rounded-lg border border-navy-700 bg-navy-950 px-3 text-sm text-white focus:border-amber-400 focus:outline-none"
                            />
                            <button
                              type="submit"
                              disabled={linking}
                              className="rounded-lg bg-amber-500 px-3 py-1.5 text-xs font-semibold text-white hover:bg-amber-400 disabled:opacity-60"
                            >
                              {linking ? "Linking…" : "Link"}
                            </button>
                            <button
                              type="button"
                              onClick={() => { setLinkingPatientId(null); setLinkError(null); }}
                              className="rounded-lg border border-navy-600 px-3 py-1.5 text-xs text-slate-400 hover:text-white"
                            >
                              Cancel
                            </button>
                          </div>
                        </form>
                      ) : (
                        <button
                          type="button"
                          onClick={() => { setLinkingPatientId(patient.id); setLinkError(null); setLinkEmail(""); }}
                          className="flex items-center gap-1.5 text-xs text-amber-400 hover:text-amber-300"
                        >
                          <Link2 className="h-3.5 w-3.5" />
                          Link patient account
                        </button>
                      )}
                    </div>
                  )}
                </div>
              );
            })}
          </div>
        )}
      </section>

      {canRequestPatientAccess && (
        <section className="rounded-3xl border border-navy-700/80 bg-navy-850/90 p-7 shadow-xl sm:p-8">
          <div className="mb-5 flex items-center gap-3">
            <KeyRound className="h-6 w-6 text-violet-300" aria-hidden="true" />
            <div>
              <h3 className="text-xl font-semibold text-white">Join a Patient with Their Code</h3>
              <p className="text-sm text-slate-300">
                Use the permanent code shared by the patient or their family.
              </p>
            </div>
          </div>

          {joinError && (
            <p role="alert" className="mb-4 rounded-xl bg-rose-50 px-4 py-3 text-sm text-rose-800">
              {joinError}
            </p>
          )}
          {joinNotice && (
            <p role="status" className="mb-4 rounded-xl bg-sky-50 px-4 py-3 text-sm text-sky-900">
              {joinNotice}
            </p>
          )}
          {accessRequestsError && (
            <p role="alert" className="mb-4 rounded-xl bg-rose-50 px-4 py-3 text-sm text-rose-800">
              {accessRequestsError}
            </p>
          )}

          <form onSubmit={(event) => void handleJoinPatient(event)} className="grid gap-4 sm:grid-cols-3">
            <label className="block space-y-2 sm:col-span-2">
              <span className="text-sm font-medium text-slate-200">Permanent patient code</span>
              <input
                type="text"
                required
                minLength={12}
                maxLength={32}
                value={shareCode}
                onChange={(event) => setShareCode(event.target.value.toUpperCase())}
                placeholder="MSH-ABCD-EFGH-JKLM-NPQR"
                autoComplete="off"
                className="min-h-12 w-full rounded-xl border border-navy-700 bg-navy-950 px-4 font-mono text-base text-white focus:border-violet-400 focus:outline-none"
              />
            </label>
            <label className="block space-y-2">
              <span className="text-sm font-medium text-slate-200">Your relationship</span>
              <input
                type="text"
                value={joinRelationship}
                onChange={(event) => setJoinRelationship(event.target.value)}
                placeholder="Daughter, brother, friend..."
                className="min-h-12 w-full rounded-xl border border-navy-700 bg-navy-950 px-4 text-base text-white focus:border-violet-400 focus:outline-none"
              />
            </label>
            <div className="sm:col-span-3">
              <button
                type="submit"
                disabled={joining}
                className="inline-flex min-h-12 items-center gap-2 rounded-xl bg-violet-500 px-6 py-3 text-base font-semibold text-white transition hover:bg-violet-400 disabled:opacity-60"
              >
                <KeyRound className="h-4 w-4" aria-hidden="true" />
                {joining ? "Sending request..." : "Request to Join"}
              </button>
            </div>
          </form>

          {accessRequests.length > 0 && (
            <div className="mt-6 space-y-3">
              <div className="flex items-center justify-between gap-3">
                <h4 className="font-semibold text-white">Your access requests</h4>
                <button
                  type="button"
                  onClick={() =>
                    void listMyPatientAccessRequests()
                      .then(setAccessRequests)
                      .catch((err: unknown) =>
                        setAccessRequestsError(
                          err instanceof Error
                            ? err.message
                            : "Could not refresh your access requests.",
                        ),
                      )
                  }
                  className="inline-flex items-center gap-1.5 text-sm font-medium text-violet-200 hover:text-violet-100"
                >
                  <RefreshCw className="h-3.5 w-3.5" aria-hidden="true" />
                  Refresh
                </button>
              </div>
              {accessRequests.map((request) => (
                <div
                  key={request.id}
                  className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-navy-700 bg-navy-900/80 px-4 py-3"
                >
                  <span className="text-sm text-slate-200">
                    {request.patient_name} · {request.relationship_label}
                  </span>
                  <span
                    className={`rounded-full px-3 py-1 text-xs font-semibold ${
                      request.status === "approved"
                        ? "bg-emerald-100 text-emerald-800"
                        : request.status === "rejected"
                          ? "bg-rose-100 text-rose-800"
                          : "bg-amber-100 text-amber-800"
                    }`}
                  >
                    {request.status === "approved" ? "Access approved" : request.status}
                  </span>
                </div>
              ))}
            </div>
          )}
        </section>
      )}

      {canCreatePatient && (
        <section className="rounded-3xl border border-navy-700/80 bg-navy-850/90 p-7 shadow-xl sm:p-8">
          <div className="mb-5 flex items-center gap-3">
            <PlusCircle className="h-6 w-6 text-violet-300" aria-hidden="true" />
            <h3 className="text-xl font-semibold text-white">Create New Patient Profile</h3>
          </div>

          {error && (
            <div className="mb-5 rounded-xl border border-rose-400/40 bg-rose-500/15 px-4 py-3 text-sm text-rose-100">
              {error}
            </div>
          )}

          <form onSubmit={(e) => void handleCreate(e)} className="grid gap-5 sm:grid-cols-2">
            <label className="block space-y-2">
              <span className="text-sm font-medium text-slate-200">Full Display Name</span>
              <input
                type="text"
                required
                minLength={2}
                value={displayName}
                onChange={(e) => setDisplayName(e.target.value)}
                placeholder="Raghavendra Rao"
                className="min-h-12 w-full rounded-xl border border-navy-700 bg-navy-950 px-4 text-base text-white focus:border-violet-400 focus:outline-none"
              />
            </label>

            <label className="block space-y-2">
              <span className="text-sm font-medium text-slate-200">Preferred Name</span>
              <input
                type="text"
                value={preferredName}
                onChange={(e) => setPreferredName(e.target.value)}
                placeholder="Dad / Appa"
                className="min-h-12 w-full rounded-xl border border-navy-700 bg-navy-950 px-4 text-base text-white focus:border-violet-400 focus:outline-none"
              />
            </label>

            <label className="block space-y-2">
              <span className="text-sm font-medium text-slate-200">Your Relationship</span>
              <input
                type="text"
                value={relationshipLabel}
                onChange={(e) => setRelationshipLabel(e.target.value)}
                placeholder="Daughter / Primary Caregiver"
                className="min-h-12 w-full rounded-xl border border-navy-700 bg-navy-950 px-4 text-base text-white focus:border-violet-400 focus:outline-none"
              />
            </label>

            <label className="block space-y-2">
              <span className="text-sm font-medium text-slate-200">Comfort & Support Notes</span>
              <input
                type="text"
                value={notes}
                onChange={(e) => setNotes(e.target.value)}
                placeholder="Enjoys classical music and garden walks"
                className="min-h-12 w-full rounded-xl border border-navy-700 bg-navy-950 px-4 text-base text-white focus:border-violet-400 focus:outline-none"
              />
            </label>

            <label className="block space-y-2 sm:col-span-2">
              <span className="text-sm font-medium text-slate-200">
                Patient&apos;s Account Email{" "}
                <span className="font-normal text-slate-400">(optional — links their self-service access immediately)</span>
              </span>
              <input
                type="email"
                value={patientUserEmail}
                onChange={(e) => setPatientUserEmail(e.target.value)}
                placeholder="patient@example.com"
                className="min-h-12 w-full rounded-xl border border-navy-700 bg-navy-950 px-4 text-base text-white focus:border-violet-400 focus:outline-none"
              />
            </label>

            <div className="sm:col-span-2">
              <button
                type="submit"
                disabled={creating}
                className="min-h-12 rounded-xl bg-violet-500 px-6 py-3 text-base font-semibold text-white transition hover:bg-violet-400 disabled:opacity-60"
              >
                {creating ? "Creating..." : "Create Patient Profile"}
              </button>
            </div>
          </form>
        </section>
      )}
    </div>
  );
}
