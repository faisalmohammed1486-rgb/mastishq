import { useState, type FormEvent } from "react";
import { ArrowLeft, Loader2, UserPlus } from "lucide-react";
import { GoogleAuthSection } from "../components/GoogleAuthSection";
import { PasswordInput } from "../components/PasswordInput";
import { useAuth } from "../context/AuthContext";
import type { User, UserRole } from "../types/api";

interface RegisterPageProps {
  onSuccess: (user: User) => void;
  onNavigateLogin: () => void;
  onBack: () => void;
}

const EMAIL_PATTERN = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;

export function RegisterPage({ onSuccess, onNavigateLogin, onBack }: RegisterPageProps) {
  const { register } = useAuth();
  const [fullName, setFullName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [role, setRole] = useState<UserRole>("caregiver");
  const [relationshipTitle, setRelationshipTitle] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);

  const handleSubmit = async (event: FormEvent) => {
    event.preventDefault();
    if (submitting) return;

    const trimmedName = fullName.trim();
    const trimmedEmail = email.trim();
    if (trimmedName.length < 2) {
      setError("Full name must be at least 2 characters long.");
      return;
    }
    if (!trimmedEmail || !EMAIL_PATTERN.test(trimmedEmail)) {
      setError("Please enter a valid email address.");
      return;
    }
    if (password.length < 8) {
      setError("Password must be at least 8 characters long.");
      return;
    }

    setError(null);
    setSubmitting(true);
    try {
      const registeredUser = await register({
        full_name: trimmedName,
        email: trimmedEmail,
        password,
        role,
        relationship_title:
          role === "caregiver" && relationshipTitle.trim() ? relationshipTitle.trim() : undefined,
      });
      onSuccess(registeredUser);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Registration failed.");
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="mx-auto max-w-lg py-6">
      <button
        type="button"
        onClick={onBack}
        className="mb-5 inline-flex min-h-11 items-center gap-2 rounded-xl px-3 py-2 text-sm font-medium text-violet-200 hover:bg-navy-800"
      >
        <ArrowLeft className="h-4 w-4" aria-hidden="true" />
        Back to Overview
      </button>

      <section className="rounded-3xl border border-navy-700/80 bg-navy-850/90 p-7 shadow-xl sm:p-9">
        <div className="mb-6 space-y-2">
          <div className="inline-flex h-12 w-12 items-center justify-center rounded-2xl bg-violet-500/20 text-violet-300 ring-1 ring-violet-400/35">
            <UserPlus className="h-6 w-6" aria-hidden="true" />
          </div>
          <h2 className="text-2xl font-bold text-white">Create a Masthishq Account</h2>
          <p className="text-sm text-slate-300">
            Register as a caregiver to build and verify memories, or as a patient for guided access.
          </p>
        </div>

        {error && (
          <div
            role="alert"
            className="mb-5 rounded-xl border border-rose-400/40 bg-rose-500/15 px-4 py-3 text-sm text-rose-100"
          >
            {error}
          </div>
        )}

        <form noValidate onSubmit={(e) => void handleSubmit(e)} className="space-y-5">
          <div className="space-y-2">
            <span className="block text-sm font-medium text-slate-200">Account Role</span>
            <div className="grid grid-cols-2 gap-3">
              {(["caregiver", "patient"] as const).map((option) => (
                <button
                  key={option}
                  type="button"
                  disabled={submitting}
                  onClick={() => setRole(option)}
                  className={`min-h-12 rounded-xl border px-4 py-2.5 text-sm font-semibold capitalize transition ${
                    role === option
                      ? "border-violet-400 bg-violet-500/25 text-white"
                      : "border-navy-700 bg-navy-950 text-slate-300 hover:border-navy-600"
                  }`}
                >
                  {option}
                </button>
              ))}
            </div>
          </div>

          <label className="block space-y-2">
            <span className="text-sm font-medium text-slate-200">Full Name</span>
            <input
              type="text"
              required
              minLength={2}
              disabled={submitting}
              value={fullName}
              onChange={(e) => setFullName(e.target.value)}
              placeholder="Meera Sharma"
              className="min-h-12 w-full rounded-xl border border-navy-700 bg-navy-950 px-4 text-base text-white placeholder:text-slate-500 focus:border-violet-400 focus:outline-none disabled:opacity-60"
            />
          </label>

          <label className="block space-y-2">
            <span className="text-sm font-medium text-slate-200">Email Address</span>
            <input
              type="email"
              required
              disabled={submitting}
              autoComplete="email"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              placeholder="meera@example.com"
              className="min-h-12 w-full rounded-xl border border-navy-700 bg-navy-950 px-4 text-base text-white placeholder:text-slate-500 focus:border-violet-400 focus:outline-none disabled:opacity-60"
            />
          </label>

          <PasswordInput
            label="Password (min 8 characters)"
            value={password}
            onChange={setPassword}
            placeholder="Choose a strong password"
            autoComplete="new-password"
            minLength={8}
            disabled={submitting}
            hint="Use at least 8 characters. Passwords are encrypted with bcrypt and never logged."
          />

          {role === "caregiver" && (
            <label className="block space-y-2">
              <span className="text-sm font-medium text-slate-200">
                Relationship Title <span className="text-slate-400">(optional)</span>
              </span>
              <input
                type="text"
                disabled={submitting}
                value={relationshipTitle}
                onChange={(e) => setRelationshipTitle(e.target.value)}
                placeholder="Daughter / Primary Caregiver"
                className="min-h-12 w-full rounded-xl border border-navy-700 bg-navy-950 px-4 text-base text-white placeholder:text-slate-500 focus:border-violet-400 focus:outline-none disabled:opacity-60"
              />
            </label>
          )}

          <button
            type="submit"
            disabled={submitting}
            className="inline-flex min-h-12 w-full items-center justify-center gap-2 rounded-xl bg-violet-500 px-5 py-3 text-base font-semibold text-white shadow-md shadow-violet-950/50 transition hover:bg-violet-400 disabled:cursor-not-allowed disabled:opacity-60"
          >
            {submitting ? (
              <>
                <Loader2 className="h-5 w-5 animate-spin" aria-hidden="true" />
                <span>Creating account...</span>
              </>
            ) : (
              "Create Account"
            )}
          </button>
        </form>

        <div className="mt-5">
          <GoogleAuthSection
            mode="register"
            disabled={submitting}
            onAuthenticated={onSuccess}
            onError={setError}
          />
        </div>

        <p className="mt-6 text-center text-sm text-slate-300">
          Already registered?{" "}
          <button
            type="button"
            onClick={onNavigateLogin}
            className="font-semibold text-violet-300 underline underline-offset-4 hover:text-violet-200"
          >
            Sign in
          </button>
        </p>
      </section>
    </div>
  );
}
