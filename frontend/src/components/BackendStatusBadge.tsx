import { RefreshCw, CheckCircle2, AlertCircle } from "lucide-react";
import type { HealthStatus } from "../types/api";

interface BackendStatusBadgeProps {
  health: HealthStatus | null;
  loading: boolean;
  error: string | null;
  onRefresh: () => void;
}

export function BackendStatusBadge({
  health,
  loading,
  error,
  onRefresh,
}: BackendStatusBadgeProps) {
  const isOnline = health?.status === "ok";

  return (
    <div
      className="flex flex-wrap items-center justify-between gap-4 rounded-2xl border border-navy-700/80 bg-navy-850/90 px-5 py-4 shadow-sm"
      role="status"
      aria-live="polite"
    >
      <div className="flex items-center gap-3">
        {isOnline ? (
          <CheckCircle2 className="h-6 w-6 shrink-0 text-emerald-400" aria-hidden="true" />
        ) : (
          <AlertCircle className="h-6 w-6 shrink-0 text-violet-300" aria-hidden="true" />
        )}
        <div>
          <p className="text-sm font-semibold text-slate-100">
            {loading
              ? "Checking backend service..."
              : isOnline
                ? `Backend Connected (${health.service} v${health.version})`
                : "Backend Offline — Running Frontend Independently"}
          </p>
          <p className="text-xs text-slate-300">
            {isOnline
              ? `Environment: ${health.environment} · Foundation: ${health.phase}`
              : error
                ? "Start FastAPI on port 8000 to verify live API connectivity."
                : "Ready to connect when the API server is started."}
          </p>
        </div>
      </div>

      <button
        type="button"
        onClick={onRefresh}
        disabled={loading}
        className="inline-flex min-h-11 items-center gap-2 rounded-xl border border-violet-400/40 bg-violet-500/15 px-4 py-2 text-sm font-medium text-violet-100 transition hover:bg-violet-500/25 disabled:cursor-not-allowed disabled:opacity-60"
      >
        <RefreshCw className={`h-4 w-4 ${loading ? "animate-spin" : ""}`} aria-hidden="true" />
        <span>Refresh Status</span>
      </button>
    </div>
  );
}
