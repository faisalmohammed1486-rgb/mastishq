import { useState, type FormEvent } from "react";
import { ArrowLeft, Loader2, LogIn } from "lucide-react";
import { GoogleAuthSection } from "../components/GoogleAuthSection";
import { PasswordInput } from "../components/PasswordInput";
import { useAuth } from "../context/AuthContext";
import type { User } from "../types/api";

interface LoginPageProps {
  onSuccess: (user: User) => void;
  onNavigateRegister: () => void;
  onBack: () => void;
}

const EMAIL_PATTERN = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;

export function LoginPage({ onSuccess, onNavigateRegister, onBack }: LoginPageProps) {
  const { login } = useAuth();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);

  const handleSubmit = async (event: FormEvent) => {
    event.preventDefault();
    if (submitting) return;

    const trimmedEmail = email.trim();
    if (!trimmedEmail || !EMAIL_PATTERN.test(trimmedEmail)) {
      setError("Please enter a valid email address.");
      return;
    }
    if (!password) {
      setError("Please enter your password.");
      return;
    }

    setError(null);
    setSubmitting(true);
    try {
      const signedInUser = await login({ email: trimmedEmail, password });
      onSuccess(signedInUser);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Unable to sign in.");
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
            <LogIn className="h-6 w-6" aria-hidden="true" />
          </div>
          <h2 className="text-2xl font-bold text-white">Sign in to Masthishq</h2>
          <p className="text-sm text-slate-300">
            After sign in, your account opens its dedicated Patient Assistive Mode or Caregiver & Family Portal.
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
          <label className="block space-y-2">
            <span className="text-sm font-medium text-slate-200">Email Address</span>
            <input
              type="email"
              required
              disabled={submitting}
              autoComplete="email"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              placeholder="caregiver@example.com"
              className="min-h-12 w-full rounded-xl border border-navy-700 bg-navy-950 px-4 text-base text-white placeholder:text-slate-500 focus:border-violet-400 focus:outline-none disabled:opacity-60"
            />
          </label>

          <PasswordInput
            label="Password"
            value={password}
            onChange={setPassword}
            placeholder="Enter your password"
            autoComplete="current-password"
            disabled={submitting}
          />

          <button
            type="submit"
            disabled={submitting}
            className="inline-flex min-h-12 w-full items-center justify-center gap-2 rounded-xl bg-violet-500 px-5 py-3 text-base font-semibold text-white shadow-md shadow-violet-950/50 transition hover:bg-violet-400 disabled:cursor-not-allowed disabled:opacity-60"
          >
            {submitting ? (
              <>
                <Loader2 className="h-5 w-5 animate-spin" aria-hidden="true" />
                <span>Signing in...</span>
              </>
            ) : (
              "Sign In"
            )}
          </button>
        </form>

        <div className="mt-5">
          <GoogleAuthSection
            mode="signin"
            disabled={submitting}
            onAuthenticated={onSuccess}
            onError={setError}
          />
        </div>

        <p className="mt-6 text-center text-sm text-slate-300">
          Need an account?{" "}
          <button
            type="button"
            onClick={onNavigateRegister}
            className="font-semibold text-violet-300 underline underline-offset-4 hover:text-violet-200"
          >
            Create an account
          </button>
        </p>
      </section>
    </div>
  );
}
