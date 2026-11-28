import { useState, type FormEvent } from "react";
import { CheckCircle2, PlusCircle, Users } from "lucide-react";
import { useAuth } from "../context/AuthContext";
import { createPatient } from "../services/patients";

interface PatientSelectionPageProps {
  onSelectPatient: () => void;
}

export function PatientSelectionPage({ onSelectPatient }: PatientSelectionPageProps) {
  const { user, patients, activePatient, setActivePatientId, refreshPatients } = useAuth();
  const [displayName, setDisplayName] = useState("");
  const [preferredName, setPreferredName] = useState("");
  const [relationshipLabel, setRelationshipLabel] = useState("Primary Caregiver");
  const [notes, setNotes] = useState("");
  const [creating, setCreating] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const canCreatePatient = user?.role === "caregiver" || user?.role === "administrator";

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
      });
      await refreshPatients();
      setActivePatientId(created.id);
      setDisplayName("");
      setPreferredName("");
      setNotes("");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to create patient profile.");
    } finally {
      setCreating(false);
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
              : " Ask a primary caregiver to invite or link your account."}
          </div>
        ) : (
          <div className="grid gap-4 md:grid-cols-2">
            {patients.map((patient) => {
              const isSelected = activePatient?.id === patient.id;
              return (
                <button
                  key={patient.id}
                  type="button"
                  onClick={() => {
                    setActivePatientId(patient.id);
                    onSelectPatient();
                  }}
                  className={`flex min-h-28 flex-col justify-between rounded-2xl border p-5 text-left transition ${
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
              );
            })}
          </div>
        )}
      </section>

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
