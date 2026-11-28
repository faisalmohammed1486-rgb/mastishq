import { useCallback, useEffect, useRef, useState, type FormEvent } from "react";
import { Loader2, ShieldCheck } from "lucide-react";
import { env } from "../config/env";
import { useAuth } from "../context/AuthContext";
import type { GoogleProfilePreview, User, UserRole } from "../types/api";

interface GoogleCredentialResponse {
  credential?: string;
}

interface GoogleIdApi {
  initialize: (config: {
    client_id: string;
    callback: (response: GoogleCredentialResponse) => void;
    cancel_on_tap_outside?: boolean;
  }) => void;
  renderButton: (
    parent: HTMLElement,
    options: {
      theme?: "outline" | "filled_blue" | "filled_black";
      size?: "large" | "medium" | "small";
      text?: "signin_with" | "signup_with" | "continue_with" | "signin";
      shape?: "rectangular" | "pill" | "circle" | "square";
      width?: number;
    },
  ) => void;
  prompt: (
    momentListener?: (notification: {
      isNotDisplayed?: () => boolean;
      isSkippedMoment?: () => boolean;
      isDismissedMoment?: () => boolean;
      getDismissedReason?: () => string;
    }) => void,
  ) => void;
}

declare global {
  interface Window {
    google?: {
      accounts?: {
        id?: GoogleIdApi;
      };
    };
  }
}

const GIS_SCRIPT_SRC = "https://accounts.google.com/gsi/client";

function GoogleIcon() {
  return (
    <svg className="h-5 w-5" viewBox="0 0 24 24" aria-hidden="true">
      <path
        fill="#EA4335"
        d="M12 10.2v3.9h5.5c-.2 1.3-1.5 3.9-5.5 3.9-3.3 0-6-2.7-6-6s2.7-6 6-6c1.9 0 3.1.8 3.8 1.5l2.6-2.5C16.8 3.5 14.6 2.5 12 2.5 6.8 2.5 2.5 6.8 2.5 12s4.3 9.5 9.5 9.5c5.5 0 9.1-3.8 9.1-9.2 0-.6-.1-1.1-.2-1.6H12z"
      />
      <path
        fill="#34A853"
        d="M3.7 7.6l3.2 2.3C7.7 7.8 9.7 6.3 12 6.3c1.9 0 3.1.8 3.8 1.5l2.6-2.5C16.8 3.5 14.6 2.5 12 2.5 8.3 2.5 5.1 4.6 3.7 7.6z"
      />
      <path
        fill="#FBBC05"
        d="M12 21.5c2.5 0 4.7-.8 6.3-2.3l-3-2.4c-.8.6-1.9 1-3.3 1-2.5 0-4.7-1.7-5.4-4l-3.2 2.5c1.5 3.1 4.8 5.2 8.6 5.2z"
      />
      <path
        fill="#4285F4"
        d="M21.1 12.3c0-.7-.1-1.3-.2-1.9H12v3.9h5.1c-.2 1.2-.9 2.2-2 2.9l3 2.4c1.8-1.6 3-4.1 3-7.3z"
      />
    </svg>
  );
}

interface GoogleAuthSectionProps {
  mode: "signin" | "register";
  disabled?: boolean;
  onAuthenticated: (user: User) => void;
  onError: (message: string | null) => void;
}

export function GoogleAuthSection({
  mode,
  disabled = false,
  onAuthenticated,
  onError,
}: GoogleAuthSectionProps) {
  const { loginWithGoogle, completeGoogleOnboarding } = useAuth();
  const buttonContainerRef = useRef<HTMLDivElement | null>(null);
  const busyRef = useRef(false);
  const [gisReady, setGisReady] = useState(false);
  const [gisLoadError, setGisLoadError] = useState(false);
  const [submittingGoogle, setSubmittingGoogle] = useState(false);

  const [pendingSetup, setPendingSetup] = useState<{
    setupToken: string;
    profile: GoogleProfilePreview;
  } | null>(null);
  const [role, setRole] = useState<UserRole>("caregiver");
  const [relationshipTitle, setRelationshipTitle] = useState("");
  const [completingRole, setCompletingRole] = useState(false);

  const handleGoogleCredential = useCallback(
    async (response: GoogleCredentialResponse) => {
      if (busyRef.current) return;
      if (!response.credential) {
        onError("Google sign-in was cancelled or failed to provide credentials.");
        return;
      }

      busyRef.current = true;
      setSubmittingGoogle(true);
      onError(null);
      try {
        const result = await loginWithGoogle({ id_token: response.credential });
        if (result.status === "authenticated" && result.user) {
          onAuthenticated(result.user);
          return;
        }
        if (result.status === "role_required" && result.setup_token && result.google_profile) {
          setPendingSetup({
            setupToken: result.setup_token,
            profile: result.google_profile,
          });
          return;
        }
        onError("Unexpected response during Google sign-in. Please try again.");
      } catch (err) {
        onError(err instanceof Error ? err.message : "Google sign-in failed. Please try again.");
      } finally {
        busyRef.current = false;
        setSubmittingGoogle(false);
      }
    },
    [loginWithGoogle, onAuthenticated, onError],
  );

  useEffect(() => {
    if (!env.googleClientId || typeof document === "undefined") {
      return;
    }

    const initGoogleButton = () => {
      const api = window.google?.accounts?.id;
      if (!api || !buttonContainerRef.current) return false;

      api.initialize({
        client_id: env.googleClientId,
        callback: (res) => {
          void handleGoogleCredential(res);
        },
        cancel_on_tap_outside: true,
      });
      buttonContainerRef.current.innerHTML = "";
      api.renderButton(buttonContainerRef.current, {
        theme: "filled_black",
        size: "large",
        shape: "rectangular",
        text: mode === "register" ? "signup_with" : "continue_with",
        width: 360,
      });
      setGisReady(true);
      return true;
    };

    if (initGoogleButton()) {
      return;
    }

    let script = document.querySelector<HTMLScriptElement>(`script[src="${GIS_SCRIPT_SRC}"]`);
    const onLoad = () => {
      if (!initGoogleButton()) {
        setGisLoadError(true);
      }
    };
    const onErrorScript = () => setGisLoadError(true);

    if (!script) {
      script = document.createElement("script");
      script.src = GIS_SCRIPT_SRC;
      script.async = true;
      script.defer = true;
      document.head.appendChild(script);
    }
    script.addEventListener("load", onLoad);
    script.addEventListener("error", onErrorScript);
    return () => {
      script?.removeEventListener("load", onLoad);
      script?.removeEventListener("error", onErrorScript);
    };
  }, [handleGoogleCredential, mode]);

  const handleFallbackClick = () => {
    onError(null);
    if (!env.googleClientId) {
      onError(
        "Google Sign-In is not configured yet. Add VITE_GOOGLE_CLIENT_ID to frontend/.env and GOOGLE_CLIENT_ID to backend/.env.",
      );
      return;
    }
    if (gisLoadError || !window.google?.accounts?.id) {
      onError(
        "Could not load Google Sign-In services. Please check your network connection or ad-blocker and try again.",
      );
      return;
    }
    window.google.accounts.id.prompt((notification) => {
      if (notification.isDismissedMoment?.() && notification.getDismissedReason?.() !== "credential_returned") {
        onError("Google sign-in was cancelled before completion.");
      } else if (notification.isNotDisplayed?.() || notification.isSkippedMoment?.()) {
        onError("Google sign-in prompt was dismissed or blocked by the browser. Please allow popups and try again.");
      }
    });
  };

  const handleCompleteRole = async (event: FormEvent) => {
    event.preventDefault();
    if (!pendingSetup || completingRole) return;

    setCompletingRole(true);
    onError(null);
    try {
      const user = await completeGoogleOnboarding({
        setup_token: pendingSetup.setupToken,
        role,
        relationship_title:
          role === "caregiver" && relationshipTitle.trim() ? relationshipTitle.trim() : undefined,
      });
      setPendingSetup(null);
      onAuthenticated(user);
    } catch (err) {
      onError(
        err instanceof Error ? err.message : "Could not complete Google account setup.",
      );
    } finally {
      setCompletingRole(false);
    }
  };

  const isBusy = disabled || submittingGoogle || completingRole;

  return (
    <div className="space-y-4">
      <div className="relative flex items-center py-1">
        <div className="flex-grow border-t border-navy-700" />
        <span className="mx-3 text-xs font-medium uppercase tracking-wider text-slate-400">
          or
        </span>
        <div className="flex-grow border-t border-navy-700" />
      </div>

      {env.googleClientId && (
        <div
          ref={buttonContainerRef}
          className={`flex justify-center ${gisReady ? "" : "hidden"} ${
            isBusy ? "pointer-events-none opacity-60" : ""
          }`}
        />
      )}

      {(!env.googleClientId || !gisReady) && (
        <button
          type="button"
          disabled={isBusy}
          onClick={handleFallbackClick}
          className="flex min-h-12 w-full items-center justify-center gap-3 rounded-xl border border-navy-700 bg-navy-900 px-5 py-3 text-base font-semibold text-white transition hover:border-violet-400/60 hover:bg-navy-800 disabled:cursor-not-allowed disabled:opacity-60"
        >
          {submittingGoogle ? (
            <>
              <Loader2 className="h-5 w-5 animate-spin text-violet-300" aria-hidden="true" />
              <span>Signing in with Google...</span>
            </>
          ) : (
            <>
              <GoogleIcon />
              <span>Continue with Google</span>
            </>
          )}
        </button>
      )}

      {pendingSetup && (
        <div
          role="dialog"
          aria-modal="true"
          aria-labelledby="google-role-modal-title"
          className="fixed inset-0 z-50 flex items-center justify-center bg-navy-950/80 p-4 backdrop-blur-sm"
        >
          <div className="w-full max-w-md rounded-3xl border border-violet-400/35 bg-navy-850 p-7 shadow-2xl">
            <div className="mb-5 space-y-2">
              <div className="inline-flex h-11 w-11 items-center justify-center rounded-2xl bg-violet-500/20 text-violet-300 ring-1 ring-violet-400/35">
                <ShieldCheck className="h-5 w-5" aria-hidden="true" />
              </div>
              <h3 id="google-role-modal-title" className="text-xl font-bold text-white">
                Complete your Masthishq profile
              </h3>
              <p className="text-sm text-slate-300">
                Signed in as <span className="font-semibold text-violet-200">{pendingSetup.profile.full_name}</span>{" "}
                ({pendingSetup.profile.email}). Choose how you will use Masthishq:
              </p>
            </div>

            <form onSubmit={(e) => void handleCompleteRole(e)} className="space-y-5">
              <div className="space-y-2">
                <span className="block text-sm font-medium text-slate-200">Account Role</span>
                <div className="grid grid-cols-2 gap-3">
                  {(["caregiver", "patient"] as const).map((option) => (
                    <button
                      key={option}
                      type="button"
                      disabled={completingRole}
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

              {role === "caregiver" && (
                <label className="block space-y-2">
                  <span className="text-sm font-medium text-slate-200">
                    Relationship Title <span className="text-slate-400">(optional)</span>
                  </span>
                  <input
                    type="text"
                    disabled={completingRole}
                    value={relationshipTitle}
                    onChange={(e) => setRelationshipTitle(e.target.value)}
                    placeholder="Daughter / Primary Caregiver"
                    className="min-h-12 w-full rounded-xl border border-navy-700 bg-navy-950 px-4 text-base text-white placeholder:text-slate-500 focus:border-violet-400 focus:outline-none"
                  />
                </label>
              )}

              <div className="flex gap-3 pt-1">
                <button
                  type="button"
                  disabled={completingRole}
                  onClick={() => {
                    setPendingSetup(null);
                    onError("Google account setup was cancelled.");
                  }}
                  className="min-h-12 flex-1 rounded-xl border border-navy-700 bg-navy-900 px-4 py-2.5 text-sm font-semibold text-slate-300 hover:border-navy-600 disabled:opacity-60"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  disabled={completingRole}
                  className="inline-flex min-h-12 flex-1 items-center justify-center gap-2 rounded-xl bg-violet-500 px-4 py-2.5 text-sm font-semibold text-white transition hover:bg-violet-400 disabled:opacity-60"
                >
                  {completingRole ? (
                    <>
                      <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
                      <span>Creating...</span>
                    </>
                  ) : (
                    "Continue"
                  )}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  );
}
