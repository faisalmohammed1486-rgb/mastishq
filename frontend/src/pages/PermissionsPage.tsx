import { useCallback, useEffect, useState, type FormEvent } from "react";
import { History, ShieldCheck, UserPlus } from "lucide-react";
import { useAuth } from "../context/AuthContext";
import {
  assignCaregiver,
  listPatientAuditLogs,
  listPatientCaregivers,
  listPatientConsents,
  updateCaregiverRelationship,
  updatePatientConsent,
} from "../services/patients";
import type {
  AuditLogEntry,
  CaregiverRelationship,
  ConsentRecord,
  ConsentStatus,
  PermissionLevel,
} from "../types/api";
import {
  canManagePatientCaregivers,
  canManagePatientConsents,
} from "../utils/patientPermissions";

export function PermissionsPage() {
  const { user, activePatient } = useAuth();
  const [caregivers, setCaregivers] = useState<CaregiverRelationship[]>([]);
  const [consents, setConsents] = useState<ConsentRecord[]>([]);
  const [auditLogs, setAuditLogs] = useState<AuditLogEntry[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);

  // Assign caregiver form
  const [email, setEmail] = useState("");
  const [relationshipLabel, setRelationshipLabel] = useState("Family Contributor");
  const [permissionLevel, setPermissionLevel] = useState<PermissionLevel>("contributor");
  const [canManageMemories, setCanManageMemories] = useState(true);
  const [grantConsentManagement, setGrantConsentManagement] = useState(false);
  const [submitting, setSubmitting] = useState(false);

  const loadGovernance = useCallback(async () => {
    if (!activePatient) return;
    setLoading(true);
    setError(null);
    try {
      const [cg, cs, logs] = await Promise.all([
        listPatientCaregivers(activePatient.id),
        listPatientConsents(activePatient.id),
        listPatientAuditLogs(activePatient.id, 20),
      ]);
      setCaregivers(cg);
      setConsents(cs);
      setAuditLogs(logs);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load caregiver permissions.");
    } finally {
      setLoading(false);
    }
  }, [activePatient]);

  useEffect(() => {
    void loadGovernance();
  }, [loadGovernance]);

  if (!activePatient) {
    return (
      <div className="rounded-3xl border border-navy-700/80 bg-navy-850/90 p-8 text-center text-slate-300">
        Select a patient profile first to manage caregiver permissions and consent settings.
      </div>
    );
  }

  const canManageConsentSettings = canManagePatientConsents(user, activePatient, caregivers);
  const canManageCaregivers = canManagePatientCaregivers(user, caregivers);

  const handleAssignCaregiver = async (event: FormEvent) => {
    event.preventDefault();
    setSubmitting(true);
    setError(null);
    try {
      await assignCaregiver(activePatient.id, {
        caregiver_email: email,
        relationship_label: relationshipLabel,
        permission_level: permissionLevel,
        can_manage_memories: canManageMemories,
        can_manage_consents: grantConsentManagement,
      });
      setEmail("");
      await loadGovernance();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Unable to assign caregiver.");
    } finally {
      setSubmitting(false);
    }
  };

  const handleToggleRelationshipStatus = async (rel: CaregiverRelationship) => {
    setError(null);
    try {
      const nextStatus = rel.status === "active" ? "revoked" : "active";
      await updateCaregiverRelationship(activePatient.id, rel.id, { status: nextStatus });
      await loadGovernance();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Unable to update caregiver status.");
    }
  };

  const handleToggleConsent = async (consent: ConsentRecord) => {
    setError(null);
    try {
      const nextStatus: ConsentStatus = consent.status === "granted" ? "revoked" : "granted";
      await updatePatientConsent(activePatient.id, consent.scope, nextStatus);
      await loadGovernance();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Unable to update consent.");
    }
  };

  return (
    <div className="space-y-8">
      {error && (
        <div
          role="alert"
          className="rounded-2xl border border-rose-400/40 bg-rose-500/15 px-5 py-4 text-sm text-rose-100"
        >
          {error}
        </div>
      )}

      {/* Caregiver Permissions */}
      <section className="rounded-3xl border border-navy-700/80 bg-navy-850/90 p-6 shadow-xl sm:p-8">
        <div className="mb-6 flex items-center gap-3">
          <UserPlus className="h-6 w-6 text-violet-300" aria-hidden="true" />
          <div>
            <h2 className="text-xl font-bold text-white">
              Caregiver Permissions — {activePatient.display_name}
            </h2>
            <p className="text-xs text-slate-300">
              Manage caregiver access and privacy consents. Shared memories do not require approval.
            </p>
          </div>
        </div>

        <div className="space-y-3">
          {caregivers.map((rel) => (
            <div
              key={rel.id}
              className="flex flex-wrap items-center justify-between gap-4 rounded-2xl border border-navy-700 bg-navy-900/90 p-4"
            >
              <div>
                <p className="font-semibold text-white">
                  {rel.caregiver_name}{" "}
                  <span className="text-xs font-normal text-slate-400">({rel.caregiver_email})</span>
                </p>
                <p className="text-xs text-slate-300">
                  {rel.relationship_label} · Tier:{" "}
                  <span className="capitalize text-violet-200">{rel.permission_level}</span> ·
                  Memories: {rel.can_manage_memories ? "Yes" : "No"} · Consents:{" "}
                  {rel.can_manage_consents ? "Yes" : "No"}
                </p>
              </div>

              <div className="flex items-center gap-3">
                <span
                  className={`rounded-full px-3 py-1 text-xs font-semibold capitalize ${
                    rel.status === "active"
                      ? "bg-emerald-500/20 text-emerald-200"
                      : "bg-rose-500/20 text-rose-200"
                  }`}
                >
                  {rel.status}
                </span>
                {canManageCaregivers && (
                  <button
                    type="button"
                    onClick={() => void handleToggleRelationshipStatus(rel)}
                    className="min-h-10 rounded-xl border border-navy-700 bg-navy-950 px-3.5 text-xs font-semibold text-slate-200 hover:border-violet-400"
                  >
                    {rel.status === "active" ? "Revoke Access" : "Restore Access"}
                  </button>
                )}
              </div>
            </div>
          ))}
        </div>

        {canManageCaregivers ? (
          <form
            onSubmit={(e) => void handleAssignCaregiver(e)}
            className="mt-6 grid gap-4 border-t border-navy-700/70 pt-6 sm:grid-cols-2"
          >
            <label className="block space-y-1.5">
              <span className="text-sm font-medium text-slate-200">Caregiver Email</span>
              <input
                type="email"
                required
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                placeholder="registered.caregiver@example.com"
                className="min-h-11 w-full rounded-xl border border-navy-700 bg-navy-950 px-4 text-sm text-white focus:border-violet-400 focus:outline-none"
              />
            </label>

            <label className="block space-y-1.5">
              <span className="text-sm font-medium text-slate-200">Relationship Label</span>
              <input
                type="text"
                required
                value={relationshipLabel}
                onChange={(e) => setRelationshipLabel(e.target.value)}
                className="min-h-11 w-full rounded-xl border border-navy-700 bg-navy-950 px-4 text-sm text-white focus:border-violet-400 focus:outline-none"
              />
            </label>

            <label className="block space-y-1.5">
              <span className="text-sm font-medium text-slate-200">Permission Tier</span>
              <select
                value={permissionLevel}
                onChange={(e) => setPermissionLevel(e.target.value as PermissionLevel)}
                className="min-h-11 w-full rounded-xl border border-navy-700 bg-navy-950 px-3 text-sm text-white focus:border-violet-400 focus:outline-none"
              >
                <option value="primary">Primary Caregiver</option>
                <option value="contributor">Contributor</option>
                <option value="viewer">Viewer (Read Only)</option>
              </select>
            </label>

            <div className="flex flex-wrap items-center gap-5 pt-5 text-sm text-slate-200">
              <label className="inline-flex items-center gap-2">
                <input
                  type="checkbox"
                  checked={canManageMemories}
                  onChange={(e) => setCanManageMemories(e.target.checked)}
                  className="h-4 w-4 accent-violet-500"
                />
                Can manage memories
              </label>
              <label className="inline-flex items-center gap-2">
                <input
                  type="checkbox"
                  checked={grantConsentManagement}
                  onChange={(e) => setGrantConsentManagement(e.target.checked)}
                  className="h-4 w-4 accent-violet-500"
                />
                Can manage consents
              </label>
            </div>

            <div className="sm:col-span-2">
              <button
                type="submit"
                disabled={submitting || loading}
                className="min-h-11 rounded-xl bg-violet-500 px-5 text-sm font-semibold text-white transition hover:bg-violet-400 disabled:opacity-60"
              >
                {submitting ? "Assigning..." : "Grant Caregiver Access"}
              </button>
            </div>
          </form>
        ) : (
          <p className="mt-6 border-t border-navy-700/70 pt-6 text-sm text-slate-300">
            Only a primary caregiver or administrator can add or revoke caregiver access.
          </p>
        )}
      </section>

      {/* Consent Controls */}
      <section className="rounded-3xl border border-navy-700/80 bg-navy-850/90 p-6 shadow-xl sm:p-8">
        <div className="mb-5 flex items-center gap-3">
          <ShieldCheck className="h-6 w-6 text-violet-300" aria-hidden="true" />
          <div>
            <h3 className="text-xl font-semibold text-white">Explicit Consent Controls</h3>
            <p className="text-xs text-slate-300">
              Revoking semantic indexing immediately removes this patient&apos;s vector embeddings
              from Qdrant.
            </p>
          </div>
        </div>

        <div className="grid gap-4 sm:grid-cols-2">
          {consents.map((consent) => (
            <div
              key={consent.id}
              className="flex items-center justify-between gap-4 rounded-2xl border border-navy-700 bg-navy-900/90 p-4"
            >
              <div>
                <p className="text-sm font-semibold text-white">
                  {consent.scope.replace(/_/g, " ")}
                </p>
                <p className="text-xs capitalize text-slate-300">Status: {consent.status}</p>
              </div>
              {canManageConsentSettings && (
                <button
                  type="button"
                  onClick={() => void handleToggleConsent(consent)}
                  className={`min-h-10 rounded-xl px-4 text-xs font-semibold transition ${
                    consent.status === "granted"
                      ? "border border-emerald-400/40 bg-emerald-500/20 text-emerald-100 hover:bg-emerald-500/30"
                      : "border border-violet-400/40 bg-violet-500/20 text-violet-100 hover:bg-violet-500/30"
                  }`}
                >
                  {consent.status === "granted" ? "Revoke" : "Grant"}
                </button>
              )}
            </div>
          ))}
        </div>
        {!canManageConsentSettings && (
          <p className="mt-4 text-sm text-slate-300">
            Consent changes are available to the patient, a primary caregiver, or a caregiver
            explicitly granted consent-management permission.
          </p>
        )}
      </section>

      {/* Audit Log Activity */}
      <section className="rounded-3xl border border-navy-700/80 bg-navy-850/90 p-6 shadow-xl sm:p-8">
        <div className="mb-5 flex items-center gap-3">
          <History className="h-6 w-6 text-violet-300" aria-hidden="true" />
          <h3 className="text-xl font-semibold text-white">Recent Audit History</h3>
        </div>

        {auditLogs.length === 0 ? (
          <p className="text-sm text-slate-400">No audit events recorded yet.</p>
        ) : (
          <div className="space-y-2">
            {auditLogs.map((log) => (
              <div
                key={log.id}
                className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-navy-700/70 bg-navy-900/70 px-4 py-2.5 text-xs"
              >
                <span className="font-mono font-semibold text-violet-200">{log.action}</span>
                <span className="text-slate-300">
                  {log.resource_type} · {log.status}
                </span>
                <span className="text-slate-400">
                  {new Date(log.created_at).toLocaleString()}
                </span>
              </div>
            ))}
          </div>
        )}
      </section>
    </div>
  );
}
