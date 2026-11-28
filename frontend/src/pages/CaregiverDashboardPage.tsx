import {
  BookHeart,
  CalendarClock,
  HeartHandshake,
  Mic,
  ShieldCheck,
  Users,
} from "lucide-react";
import { useAuth } from "../context/AuthContext";

type CaregiverRoute =
  | "patients"
  | "network"
  | "memories"
  | "voice-recorder"
  | "companion"
  | "permissions";

interface CaregiverDashboardPageProps {
  setRoute: (route: CaregiverRoute) => void;
}

const CAREGIVER_ACTIONS = [
  {
    route: "patients",
    title: "Patient Workspaces",
    description: "Create a patient profile, choose a workspace, or request access with a patient code.",
    icon: Users,
  },
  {
    route: "network",
    title: "Family Network",
    description: "Coordinate family contributors and review shared memories and voice messages.",
    icon: HeartHandshake,
  },
  {
    route: "memories",
    title: "Manage Memories",
    description: "Add, review, and maintain caregiver-verified memory records.",
    icon: BookHeart,
  },
  {
    route: "voice-recorder",
    title: "Record a Familiar Voice",
    description: "Create a reassuring voice message for the patient to listen to.",
    icon: Mic,
  },
  {
    route: "companion",
    title: "Routines & Reminders",
    description: "Set up daily routines, appointments, visits, and medication reminders.",
    icon: CalendarClock,
  },
  {
    route: "permissions",
    title: "Consent & Permissions",
    description: "Review the consent settings for the selected patient.",
    icon: ShieldCheck,
  },
] satisfies Array<{
  route: CaregiverRoute;
  title: string;
  description: string;
  icon: typeof Users;
}>;

export default function CaregiverDashboardPage({
  setRoute,
}: CaregiverDashboardPageProps) {
  const { user, activePatient } = useAuth();

  return (
    <div className="mx-auto max-w-[1360px] space-y-8">
      <section className="flex flex-col justify-between gap-6 rounded-3xl border border-slate-200 bg-white p-6 shadow-sm sm:p-8 lg:flex-row lg:items-center">
        <div className="flex items-center gap-5">
          <div className="flex h-16 w-16 shrink-0 items-center justify-center rounded-2xl bg-indigo-50 text-indigo-700 sm:h-20 sm:w-20">
            <HeartHandshake className="h-9 w-9" aria-hidden="true" />
          </div>
          <div>
            <p className="mb-1 text-sm font-bold uppercase tracking-wider text-indigo-800">
              Caregiver &amp; Family Portal
            </p>
            <h2 className="text-2xl font-bold tracking-tight text-slate-950 sm:text-4xl">
              Welcome{user?.full_name ? `, ${user.full_name}` : ""}
            </h2>
            <p className="mt-1 max-w-2xl text-base leading-relaxed text-slate-700 sm:text-lg">
              Manage patient profiles, care routines, consent, family contributions, and familiar voice messages.
            </p>
          </div>
        </div>
        {activePatient ? (
          <div className="rounded-2xl bg-indigo-50 px-5 py-4">
            <p className="text-xs font-semibold uppercase tracking-wide text-indigo-800">
              Selected patient
            </p>
            <p className="mt-1 text-lg font-bold text-slate-950">
              {activePatient.display_name}
            </p>
            <button
              type="button"
              onClick={() => setRoute("patients")}
              className="mt-2 text-sm font-semibold text-indigo-800 underline underline-offset-2"
            >
              Switch workspace
            </button>
          </div>
        ) : (
          <button
            type="button"
            onClick={() => setRoute("patients")}
            className="min-h-14 rounded-xl bg-indigo-700 px-6 py-3 text-base font-semibold text-white hover:bg-indigo-800"
          >
            Set up patient access
          </button>
        )}
      </section>

      <section aria-labelledby="caregiver-actions-heading" className="space-y-4">
        <div>
          <h3
            id="caregiver-actions-heading"
            className="text-xl font-semibold text-slate-950 sm:text-2xl"
          >
            Caregiver tools
          </h3>
          <p className="mt-1 text-base text-slate-700">
            Choose a workspace task. Patient assistive tools are kept in the patient interface.
          </p>
        </div>
        <div className="grid gap-5 sm:grid-cols-2 xl:grid-cols-3">
          {CAREGIVER_ACTIONS.map(({ route, title, description, icon: Icon }) => (
            <button
              key={route}
              type="button"
              onClick={() => setRoute(route)}
              className="group flex min-h-56 flex-col items-start gap-5 rounded-3xl border border-slate-200 bg-white p-6 text-left shadow-sm transition hover:-translate-y-0.5 hover:border-indigo-300 hover:shadow-md focus:outline-none focus-visible:ring-2 focus-visible:ring-indigo-700 sm:p-7"
            >
              <span className="flex h-14 w-14 items-center justify-center rounded-2xl bg-indigo-50 text-indigo-800">
                <Icon className="h-7 w-7" aria-hidden="true" />
              </span>
              <span>
                <span className="block text-lg font-semibold text-slate-950">
                  {title}
                </span>
                <span className="mt-1 block text-base leading-relaxed text-slate-700">
                  {description}
                </span>
              </span>
            </button>
          ))}
        </div>
      </section>
    </div>
  );
}
