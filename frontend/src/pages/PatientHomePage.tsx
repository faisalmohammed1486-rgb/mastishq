/**
 * Phase 09 — Patient Home Dashboard.
 *
 * Provides a single entry point for all Masthishq features.
 * Fetches the unified orchestrator status to show which features are
 * available for the active patient based on consent grants.
 *
 * Design: calm light surfaces, large accessible tiles, and clear consent states.
 */

import {
  BookHeart,
  CalendarClock,
  Eye,
  HeartHandshake,
  Loader2,
  MessageCircleHeart,
  Mic,
  ScanFace,
  Volume2,
  Clock,
  AlertTriangle,
  Lock,
} from "lucide-react";
import { useEffect, useState } from "react";
import { useAuth } from "../context/AuthContext";
import {
  getPatientOrchestratorStatus,
  type FeatureAvailabilityResponse,
  type FeatureId,
} from "../services/orchestrator";

type AppRoute =
  | "landing"
  | "login"
  | "register"
  | "patients"
  | "memory-lane"
  | "people"
  | "awareness"
  | "companion"
  | "conversation"
  | "network"
  | "memories"
  | "permissions"
  | "profile"
  | "voice-recorder"
  | "audio-library"
  | "home";

interface PatientHomePageProps {
  setRoute: (route: AppRoute) => void;
}

// ---------------------------------------------------------------------------
// Feature tile definitions
// ---------------------------------------------------------------------------

interface FeatureTile {
  id: FeatureId;
  route: AppRoute;
  label: string;
  description: string;
  icon: typeof Clock;
  patientFacing: boolean; // true = shown to patients; false = caregiver-only
}

const FEATURE_TILES: FeatureTile[] = [
  {
    id: "memory_lane",
    route: "memory-lane",
    label: "Memory Lane",
    description: "Browse your personal timeline of cherished memories.",
    icon: Clock,
    patientFacing: true,
  },
  {
    id: "memory_conversation",
    route: "conversation",
    label: "Talk",
    description: "Have a gentle conversation about your memories.",
    icon: MessageCircleHeart,
    patientFacing: true,
  },
  {
    id: "daily_companion",
    route: "companion",
    label: "Daily Companion",
    description: "Reminders, routines and your daily schedule.",
    icon: CalendarClock,
    patientFacing: true,
  },
  {
    id: "face_recognition",
    route: "people",
    label: "People",
    description: "Recognise familiar faces and remember who's who.",
    icon: ScanFace,
    patientFacing: true,
  },
  {
    id: "environmental_awareness",
    route: "awareness",
    label: "Awareness",
    description: "Understand your surroundings with a camera scan.",
    icon: Eye,
    patientFacing: true,
  },
  {
    id: "caregiver_contribution",
    route: "network",
    label: "Family Network",
    description: "Memories and messages contributed by your family.",
    icon: HeartHandshake,
    patientFacing: false,
  },
  {
    id: "familiar_voice",
    route: "voice-recorder",
    label: "Record Voice",
    description: "Record a message for your loved one.",
    icon: Mic,
    patientFacing: false,
  },
  {
    id: "familiar_voice",
    route: "audio-library",
    label: "Listen",
    description: "Listen to messages from family members.",
    icon: Volume2,
    patientFacing: true,
  },
  {
    id: "memory_lane",
    route: "memories",
    label: "Manage Memories",
    description: "Add, edit and approve memory records.",
    icon: BookHeart,
    patientFacing: false,
  },
];

// ---------------------------------------------------------------------------
// Component
// ---------------------------------------------------------------------------

export default function PatientHomePage({ setRoute }: PatientHomePageProps) {
  const { user, activePatient } = useAuth();

  const [status, setStatus] = useState<FeatureAvailabilityResponse | null>(
    null,
  );
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [now, setNow] = useState(() => new Date());

  useEffect(() => {
    const timer = window.setInterval(() => setNow(new Date()), 60_000);
    return () => window.clearInterval(timer);
  }, []);

  useEffect(() => {
    if (!activePatient?.id) {
      setLoading(false);
      return;
    }

    setLoading(true);
    setError(null);

    getPatientOrchestratorStatus(activePatient.id)
      .then(setStatus)
      .catch((err: unknown) => {
        const msg =
          err instanceof Error ? err.message : "Failed to load feature status.";
        setError(msg);
      })
      .finally(() => setLoading(false));
  }, [activePatient?.id]);

  // -------------------------------------------------------------------------
  // No active patient
  // -------------------------------------------------------------------------
  if (!activePatient) {
    return (
      <div className="rounded-3xl border border-slate-200 bg-white p-10 text-center shadow-sm">
        <p className="text-slate-300">
          No patient selected.{" "}
          <button
            type="button"
            className="font-semibold text-violet-300 underline"
            onClick={() => setRoute("patients")}
          >
            Select a patient
          </button>{" "}
          to continue.
        </p>
      </div>
    );
  }

  // -------------------------------------------------------------------------
  // Loading
  // -------------------------------------------------------------------------
  if (loading) {
    return (
      <div className="flex flex-col items-center justify-center gap-4 py-20 text-slate-600">
        <Loader2 className="h-8 w-8 animate-spin text-teal-700" />
        <p>Loading Masthishq…</p>
      </div>
    );
  }

  // -------------------------------------------------------------------------
  // Error
  // -------------------------------------------------------------------------
  if (error) {
    return (
      <div className="rounded-3xl border border-red-200 bg-red-50 p-8 text-center">
        <AlertTriangle className="mx-auto mb-3 h-8 w-8 text-red-700" />
        <p className="text-red-800">{error}</p>
        <button
          type="button"
          className="mt-4 min-h-14 rounded-xl bg-teal-700 px-6 py-3 text-base font-semibold text-white hover:bg-teal-800"
          onClick={() => {
            setLoading(true);
            setError(null);
            getPatientOrchestratorStatus(activePatient.id)
              .then(setStatus)
              .catch((err: unknown) => {
                setError(
                  err instanceof Error ? err.message : "Failed to reload.",
                );
              })
              .finally(() => setLoading(false));
          }}
        >
          Retry
        </button>
      </div>
    );
  }

  const isAvailable = (featureId: FeatureId) =>
    status?.feature_availability?.[featureId] ?? false;

  const featuredTiles = FEATURE_TILES.filter(
    (tile) => tile.patientFacing && ["awareness", "people"].includes(tile.route),
  );
  const quickTiles = FEATURE_TILES.filter(
    (tile) => tile.patientFacing && !["awareness", "people"].includes(tile.route),
  );

  // -------------------------------------------------------------------------
  // Dashboard
  // -------------------------------------------------------------------------
  return (
    <div className="mx-auto max-w-[1360px] space-y-8">
      <section className="flex flex-col justify-between gap-6 rounded-3xl border border-slate-200 bg-white p-6 shadow-sm sm:p-8 lg:flex-row lg:items-center">
        <div className="flex items-center gap-5">
          <div className="flex h-16 w-16 shrink-0 items-center justify-center rounded-2xl bg-teal-50 text-teal-800 sm:h-20 sm:w-20">
            <HeartHandshake className="h-9 w-9" aria-hidden="true" />
          </div>
          <div>
            <p className="mb-1 flex items-center gap-2 text-sm font-bold uppercase tracking-wider text-teal-800">
              <span className="h-2.5 w-2.5 rounded-full bg-teal-700" />
              Patient Assistive Mode
            </p>
            <h2 className="text-2xl font-bold tracking-tight text-slate-950 sm:text-4xl">
              Hello{activePatient.preferred_name ? `, ${activePatient.preferred_name}` : ""}
            </h2>
            <p className="mt-1 max-w-2xl text-base leading-relaxed text-slate-700 sm:text-lg">
              Welcome to your familiar space. Choose what you would like to do.
            </p>
          </div>
        </div>
        <div className="flex items-center gap-4 rounded-2xl bg-indigo-50 px-5 py-4 sm:self-start lg:self-auto">
          <div>
            <p className="font-display text-3xl font-bold tracking-tight text-slate-950 sm:text-4xl">
              {now.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" })}
            </p>
            <p className="mt-1 text-sm font-medium text-slate-700">
              {now.toLocaleDateString([], { weekday: "long", day: "numeric", month: "short" })}
            </p>
          </div>
          <Clock className="h-8 w-8 text-indigo-700" aria-hidden="true" />
        </div>
      </section>

      <section aria-label="Assistive features" className="grid items-stretch gap-6 lg:grid-cols-2">
        {featuredTiles.map((tile) => (
          <FeatureCard
            key={tile.route}
            tile={tile}
            available={isAvailable(tile.id)}
            onNavigate={() => setRoute(tile.route)}
            featured
          />
        ))}
      </section>

      <section aria-label="Quick actions" className="space-y-4">
        <div>
          <h3 className="text-xl font-semibold text-slate-950 sm:text-2xl">Quick Actions &amp; Help</h3>
          <p className="mt-1 text-base text-slate-700">Choose a feature to continue. Large buttons are designed for easy, calm use.</p>
        </div>
        <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-3">
          {quickTiles.map((tile, idx) => (
            <FeatureCard
              key={`${tile.route}-${idx}`}
              tile={tile}
              available={isAvailable(tile.id)}
              onNavigate={() => setRoute(tile.route)}
            />
          ))}
        </div>
      </section>

      {/* Caregiver tools */}
      {user?.role !== "patient" && (
        <section aria-label="Caregiver tools">
          <h3 className="mb-4 text-xl font-semibold text-slate-900">
            Family and caregiver tools
          </h3>
          <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-3">
            {FEATURE_TILES.filter((t) => !t.patientFacing).map((tile, idx) => {
              const available = isAvailable(tile.id);
              return (
                <FeatureCard
                  key={`${tile.id}-cg-${idx}`}
                  tile={tile}
                  available={available}
                  onNavigate={() => setRoute(tile.route)}
                />
              );
            })}
          </div>
        </section>
      )}

      {/* Consent note */}
      {status && Object.values(status.feature_availability).some((v) => !v) && (
        <p className="rounded-2xl bg-teal-50 px-5 py-4 text-center text-sm text-teal-950">
          Features shown as locked require additional consent grants. Visit{" "}
          <button
            type="button"
            className="font-semibold text-teal-800 underline underline-offset-2"
            onClick={() => setRoute("permissions")}
          >
            Permissions
          </button>{" "}
          to manage consent.
        </p>
      )}
    </div>
  );
}

// ---------------------------------------------------------------------------
// FeatureCard sub-component
// ---------------------------------------------------------------------------

interface FeatureCardProps {
  tile: FeatureTile;
  available: boolean;
  onNavigate: () => void;
  featured?: boolean;
}

function FeatureCard({ tile, available, onNavigate, featured = false }: FeatureCardProps) {
  const Icon = tile.icon;
  return (
    <button
      type="button"
      onClick={onNavigate}
      className={`group relative flex ${featured ? "min-h-[21rem] sm:min-h-[25rem]" : "min-h-48"} flex-col items-start justify-between gap-5 rounded-3xl border bg-white p-6 text-left shadow-sm transition hover:-translate-y-0.5 hover:shadow-md sm:p-8 focus:outline-none focus-visible:ring-2 focus-visible:ring-teal-700 ${
        available
          ? "border-slate-200 hover:border-teal-300"
          : "border-slate-200 bg-slate-100/80 opacity-90"
      }`}
      aria-disabled={!available}
    >
      {/* Icon */}
      <span
        className={`flex ${featured ? "h-16 w-16" : "h-14 w-14"} items-center justify-center rounded-2xl ${
          available
            ? "bg-teal-50 text-teal-800"
            : "bg-slate-200 text-slate-600"
        }`}
      >
        <Icon className={featured ? "h-8 w-8" : "h-7 w-7"} aria-hidden="true" />
      </span>

      {/* Text */}
      <div className="flex-1">
        <p
          className={`${featured ? "text-2xl sm:text-3xl" : "text-lg"} font-semibold ${available ? "text-slate-950" : "text-slate-600"}`}
        >
          {tile.label}
        </p>
        <p className="mt-1 text-base leading-relaxed text-slate-600">{tile.description}</p>
      </div>

      {/* Lock badge */}
      {!available && (
        <span className="absolute right-4 top-4 flex items-center gap-1 rounded-full bg-amber-100 px-3 py-1.5 text-xs font-semibold text-amber-900">
          <Lock className="h-3 w-3" aria-hidden="true" />
          Needs consent
        </span>
      )}
    </button>
  );
}
