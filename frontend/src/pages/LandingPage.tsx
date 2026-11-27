import { useCallback, useEffect, useState } from "react";
import {
  BookHeart,
  CalendarClock,
  Camera,
  MessageSquareHeart,
  ShieldCheck,
  Users,
  Volume2,
} from "lucide-react";
import { BackendStatusBadge } from "../components/BackendStatusBadge";
import { ModeSwitcher } from "../components/ModeSwitcher";
import { env } from "../config/env";
import { fetchBackendHealth } from "../services/health";
import type { ExperienceMode, HealthStatus, PlannedModule } from "../types/api";

const PLANNED_MODULES: PlannedModule[] = [
  {
    id: "memory-lane",
    title: "Memory Engine & Timeline",
    summary:
      "Patient-isolated personal memories with categories, related people, photographs, and Qdrant semantic search.",
    audience: "patient",
    targetPhase: "Phase 1 Active",
  },
  {
    id: "environmental-awareness",
    title: "AI Environmental Awareness",
    summary:
      "Familiar object and face recognition paired with personal memory cues and gentle spoken descriptions.",
    audience: "patient",
    targetPhase: "Phase 4",
  },
  {
    id: "daily-companion",
    title: "Daily Life Companion",
    summary:
      "Predictable daily routines, caregiver-authored reminders, and medication schedule prompts with notifications.",
    audience: "shared",
    targetPhase: "Phase 3",
  },
  {
    id: "memory-conversation",
    title: "Memory Conversation",
    summary:
      "Natural-language voice and text dialogue grounded strictly in verified family records via RAG.",
    audience: "patient",
    targetPhase: "Phase 3",
  },
  {
    id: "caregiver-network",
    title: "Caregiver Permissions & Consent",
    summary:
      "Multi-contributor family workspace with memory verification workflows, consent controls, and audit logs.",
    audience: "caregiver",
    targetPhase: "Phase 1 Active",
  },
  {
    id: "voice-messages",
    title: "Familiar Voice Messages",
    summary:
      "Encrypted storage and warm, single-tap playback of reassuring voice recordings from loved ones.",
    audience: "shared",
    targetPhase: "Phase 2",
  },
];

const MODULE_ICONS: Record<string, typeof BookHeart> = {
  "memory-lane": BookHeart,
  "environmental-awareness": Camera,
  "daily-companion": CalendarClock,
  "memory-conversation": MessageSquareHeart,
  "caregiver-network": Users,
  "voice-messages": Volume2,
};

interface LandingPageProps {
  onNavigateLogin?: () => void;
  onNavigateRegister?: () => void;
  onEnterWorkspace?: () => void;
  isAuthenticated?: boolean;
}

export function LandingPage({
  onNavigateLogin,
  onNavigateRegister,
  onEnterWorkspace,
  isAuthenticated = false,
}: LandingPageProps) {
  const [mode, setMode] = useState<ExperienceMode>("patient");
  const [health, setHealth] = useState<HealthStatus | null>(null);
  const [loading, setLoading] = useState<boolean>(true);
  const [error, setError] = useState<string | null>(null);

  const checkHealth = useCallback(async () => {
    setLoading(true);
    setError(null);
    const controller = new AbortController();
    try {
      const data = await fetchBackendHealth(controller.signal);
      setHealth(data);
    } catch (err) {
      setHealth(null);
      setError(err instanceof Error ? err.message : "Unable to reach backend");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void checkHealth();
  }, [checkHealth]);

  const visibleModules = PLANNED_MODULES.filter((item) =>
    mode === "patient"
      ? item.audience === "patient" || item.audience === "shared"
      : item.audience === "caregiver" || item.audience === "shared",
  );

  return (
    <div className="flex flex-col gap-8 py-4">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <p className="text-xs font-semibold tracking-wide text-violet-200 uppercase">
            {env.appName} · Phase 01 Core Memory Engine
          </p>
        </div>
        <ModeSwitcher mode={mode} onChange={setMode} />
      </div>

      <section className="rounded-3xl border border-navy-700/80 bg-navy-850/75 p-6 shadow-xl sm:p-10">
        <div className="max-w-3xl space-y-4">
          <span className="inline-flex items-center gap-2 rounded-full border border-violet-400/35 bg-violet-500/15 px-3.5 py-1 text-xs font-semibold tracking-wide text-violet-200 uppercase">
            <ShieldCheck className="h-4 w-4" aria-hidden="true" />
            Assistive Support — Non-Diagnostic
          </span>

          <h2 className="text-3xl font-bold tracking-tight text-white sm:text-4xl">
            {mode === "patient"
              ? "A calm space to reconnect with familiar faces, voices, and daily moments."
              : "A trusted workspace for families and caregivers to curate safe memories."}
          </h2>

          <p className="text-base leading-relaxed text-slate-200 sm:text-lg">
            {mode === "patient"
              ? "Patient Mode is designed for low cognitive load: high-contrast typography, large touch targets, and gentle, caregiver-verified memory cues."
              : "Caregiver Mode is designed for authorized family contributors to review memories, manage patient-level consent, and maintain daily routines."}
          </p>

          <div className="flex flex-wrap gap-3 pt-2">
            {isAuthenticated ? (
              <button
                type="button"
                onClick={onEnterWorkspace}
                className="min-h-12 rounded-xl bg-violet-500 px-6 py-3 text-base font-semibold text-white shadow-md shadow-violet-950/50 transition hover:bg-violet-400"
              >
                Open Patient Workspace
              </button>
            ) : (
              <>
                <button
                  type="button"
                  onClick={onNavigateLogin}
                  className="min-h-12 rounded-xl bg-violet-500 px-6 py-3 text-base font-semibold text-white shadow-md shadow-violet-950/50 transition hover:bg-violet-400"
                >
                  Sign In
                </button>
                <button
                  type="button"
                  onClick={onNavigateRegister}
                  className="min-h-12 rounded-xl border border-violet-400/40 bg-violet-500/15 px-6 py-3 text-base font-semibold text-violet-100 transition hover:bg-violet-500/25"
                >
                  Create Account
                </button>
              </>
            )}
          </div>
        </div>

        <div className="mt-8">
          <BackendStatusBadge
            health={health}
            loading={loading}
            error={error}
            onRefresh={() => void checkHealth()}
          />
        </div>
      </section>

      <section aria-labelledby="roadmap-preview-heading" className="space-y-5">
        <div>
          <h3 id="roadmap-preview-heading" className="text-xl font-semibold text-white sm:text-2xl">
            {mode === "patient" ? "Patient Capabilities" : "Caregiver Capabilities"}
          </h3>
          <p className="text-sm text-slate-300">
            Phase 01 enables authentication, patient isolation, memory CRUD, and semantic retrieval.
          </p>
        </div>

        <div className="grid gap-5 md:grid-cols-2">
          {visibleModules.map((module) => {
            const Icon = MODULE_ICONS[module.id] ?? BookHeart;
            return (
              <article
                key={module.id}
                className="flex flex-col justify-between rounded-2xl border border-navy-700/80 bg-navy-850/90 p-6 transition hover:border-violet-400/45"
              >
                <div className="space-y-3">
                  <div className="flex items-center justify-between gap-3">
                    <div className="flex h-11 w-11 items-center justify-center rounded-xl bg-violet-500/15 text-violet-300 ring-1 ring-violet-400/30">
                      <Icon className="h-5 w-5" aria-hidden="true" />
                    </div>
                    <span className="rounded-lg border border-navy-700 bg-navy-900 px-3 py-1 text-xs font-medium text-violet-200">
                      {module.targetPhase}
                    </span>
                  </div>

                  <h4 className="text-lg font-semibold text-white">{module.title}</h4>
                  <p className="text-sm leading-relaxed text-slate-300">{module.summary}</p>
                </div>
              </article>
            );
          })}
        </div>
      </section>

      <footer className="rounded-2xl border border-navy-700/60 bg-navy-900/80 px-6 py-5 text-sm text-slate-300">
        <p>
          <strong className="font-semibold text-slate-100">Important Notice:</strong> Masthishq is an
          assistive cognitive memory companion for individuals living with Alzheimer&apos;s disease
          and dementia. It is not a medical diagnostic or treatment system.
        </p>
      </footer>
    </div>
  );
}
