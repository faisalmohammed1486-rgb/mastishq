import { useState, type FormEvent } from "react";
import { UserCheck, LogOut } from "lucide-react";
import { useAuth } from "../context/AuthContext";
import { updateCurrentUser } from "../services/auth";

export function ProfilePage() {
  const { user, refreshUser, logout } = useAuth();
  const [fullName, setFullName] = useState(user?.full_name ?? "");
  const [relationshipTitle, setRelationshipTitle] = useState(
    user?.caregiver_profile?.relationship_title ?? "",
  );
  const [phoneNumber, setPhoneNumber] = useState(user?.caregiver_profile?.phone_number ?? "");
  const [organization, setOrganization] = useState(user?.caregiver_profile?.organization ?? "");
  const [saving, setSaving] = useState(false);
  const [feedback, setFeedback] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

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
    </div>
  );
}
