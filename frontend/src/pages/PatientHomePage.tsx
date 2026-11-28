/**
 * Phase 09 — Patient Home Dashboard.
 *
 * Provides a single entry point for all Masthishq features.
 * Fetches the unified orchestrator status to show which features are
 * available for the active patient based on consent grants.
 *
 * Design: navy/violet theme, large accessible tiles, calm and simple.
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
      <div className="rounded-3xl border border-navy-700/70 bg-navy-850/80 p-10 text-center">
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
      <div className="flex flex-col items-center justify-center gap-4 py-20 text-slate-400">
        <Loader2 className="h-8 w-8 animate-spin text-violet-400" />
        <p>Loading Masthishq…</p>
      </div>
    );
  }

  // -------------------------------------------------------------------------
  // Error
  // -------------------------------------------------------------------------
  if (error) {
    return (
      <div className="rounded-3xl border border-red-700/50 bg-red-950/30 p-8 text-center">
        <AlertTriangle className="mx-auto mb-3 h-8 w-8 text-red-400" />
        <p className="text-red-300">{error}</p>
        <button
          type="button"
          className="mt-4 rounded-xl bg-violet-600 px-6 py-2 text-sm font-semibold text-white hover:bg-violet-500"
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

  // -------------------------------------------------------------------------
  // Dashboard
  // -------------------------------------------------------------------------
  return (
    <div className="space-y-8">
      {/* Welcome header */}
      <div className="rounded-3xl border border-navy-700/70 bg-navy-850/80 px-8 py-6">
        <h2 className="text-2xl font-bold text-white">
          Hello
          {activePatient.preferred_name
            ? `, ${activePatient.preferred_name}`
            : ""}
          !
        </h2>
        <p className="mt-1 text-slate-300">
          Welcome to your Masthishq dashboard. What would you like to do today?
        </p>
      </div>

      {/* Patient-facing feature tiles */}
      <section aria-label="Your features">
        <h3 className="mb-4 text-sm font-semibold uppercase tracking-widest text-violet-300">
          Your Features
        </h3>
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
          {FEATURE_TILES.filter((t) => t.patientFacing).map((tile, idx) => {
            const available = isAvailable(tile.id);
            return (
              <FeatureCard
                key={`${tile.id}-${idx}`}
                tile={tile}
                available={available}
                onNavigate={() => setRoute(tile.route)}
              />
            );
          })}
        </div>
      </section>

      {/* Caregiver tools */}
      {user?.role !== "patient" && (
        <section aria-label="Caregiver tools">
          <h3 className="mb-4 text-sm font-semibold uppercase tracking-widest text-violet-300">
            Caregiver Tools
          </h3>
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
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
        <p className="text-center text-xs text-slate-500">
          Features shown as locked require additional consent grants. Visit{" "}
          <button
            type="button"
            className="font-semibold text-violet-400 underline"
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
}

function FeatureCard({ tile, available, onNavigate }: FeatureCardProps) {
  const Icon = tile.icon;
  return (
    <button
      type="button"
      onClick={onNavigate}
      className={`group relative flex flex-col items-start gap-3 rounded-3xl border p-6 text-left transition focus:outline-none focus-visible:ring-2 focus-visible:ring-violet-400 ${
        available
          ? "border-navy-700/70 bg-navy-850/80 hover:border-violet-400/50 hover:bg-navy-800/80"
          : "border-navy-700/40 bg-navy-900/50 opacity-70"
      }`}
      aria-disabled={!available}
    >
      {/* Icon */}
      <span
        className={`flex h-12 w-12 items-center justify-center rounded-2xl ${
          available
            ? "bg-violet-500/20 text-violet-300"
            : "bg-navy-800/60 text-slate-500"
        }`}
      >
        <Icon className="h-6 w-6" aria-hidden="true" />
      </span>

      {/* Text */}
      <div className="flex-1">
        <p
          className={`font-semibold ${available ? "text-white" : "text-slate-400"}`}
        >
          {tile.label}
        </p>
        <p className="mt-0.5 text-sm text-slate-400">{tile.description}</p>
      </div>

      {/* Lock badge */}
      {!available && (
        <span className="absolute right-4 top-4 flex items-center gap-1 rounded-lg bg-navy-800/80 px-2 py-1 text-xs text-slate-500">
          <Lock className="h-3 w-3" aria-hidden="true" />
          Needs consent
        </span>
      )}
    </button>
  );
}
