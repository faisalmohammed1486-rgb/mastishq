import { HeartHandshake, UserRound } from "lucide-react";
import type { ExperienceMode } from "../types/api";

interface ModeSwitcherProps {
  mode: ExperienceMode;
  onChange: (mode: ExperienceMode) => void;
}

export function ModeSwitcher({ mode, onChange }: ModeSwitcherProps) {
  return (
    <div
      className="inline-flex w-full max-w-md rounded-2xl border border-navy-700 bg-navy-850 p-1.5 sm:w-auto"
      role="tablist"
      aria-label="Interface mode selector"
    >
      <button
        type="button"
        role="tab"
        aria-selected={mode === "patient"}
        onClick={() => onChange("patient")}
        className={`flex min-h-12 flex-1 items-center justify-center gap-2.5 rounded-xl px-5 py-2.5 text-base font-semibold transition sm:flex-initial ${
          mode === "patient"
            ? "bg-violet-500 text-white shadow-md shadow-violet-950/50"
            : "text-slate-300 hover:bg-navy-800 hover:text-white"
        }`}
      >
        <UserRound className="h-5 w-5" aria-hidden="true" />
        <span>Patient Mode</span>
      </button>

      <button
        type="button"
        role="tab"
        aria-selected={mode === "caregiver"}
        onClick={() => onChange("caregiver")}
        className={`flex min-h-12 flex-1 items-center justify-center gap-2.5 rounded-xl px-5 py-2.5 text-base font-semibold transition sm:flex-initial ${
          mode === "caregiver"
            ? "bg-violet-500 text-white shadow-md shadow-violet-950/50"
            : "text-slate-300 hover:bg-navy-800 hover:text-white"
        }`}
      >
        <HeartHandshake className="h-5 w-5" aria-hidden="true" />
        <span>Caregiver Mode</span>
      </button>
    </div>
  );
}
