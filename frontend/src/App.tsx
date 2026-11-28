import { useState } from "react";
import {
  BookHeart,
  CalendarClock,
  Clock,
  Eye,
  HeartHandshake,
  Home,
  LogIn,
  LogOut,
  MessageCircleHeart,
  Mic,
  ScanFace,
  ShieldCheck,
  User as UserIcon,
  UserPlus,
  Users,
  Volume2,
} from "lucide-react";
import { env } from "./config/env";
import { useAuth } from "./context/AuthContext";
import { AwarenessPage } from "./pages/AwarenessPage";
import AudioLibraryPage from "./pages/AudioLibraryPage";
import { CaregiverNetworkPage } from "./pages/CaregiverNetworkPage";
import { CompanionPage } from "./pages/CompanionPage";
import { ConversationPage } from "./pages/ConversationPage";
import CaregiverDashboardPage from "./pages/CaregiverDashboardPage";
import { LandingPage } from "./pages/LandingPage";
import { LoginPage } from "./pages/LoginPage";
import PatientHomePage from "./pages/PatientHomePage";
import { MemoriesPage } from "./pages/MemoriesPage";
import { MemoryLanePage } from "./pages/MemoryLanePage";
import { PatientSelectionPage } from "./pages/PatientSelectionPage";
import { PeopleMemoryPage } from "./pages/PeopleMemoryPage";
import { PermissionsPage } from "./pages/PermissionsPage";
import { ProfilePage } from "./pages/ProfilePage";
import { RegisterPage } from "./pages/RegisterPage";
import VoiceRecorderPage from "./pages/VoiceRecorderPage";
import type { User } from "./types/api";

type AppRoute =
  | "landing"
  | "login"
  | "register"
  | "patients"
  | "home"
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
  | "audio-library";

const PRIVATE_ROUTES: AppRoute[] = [
  "patients",
  "home",
  "memory-lane",
  "people",
  "awareness",
  "companion",
  "conversation",
  "network",
  "memories",
  "permissions",
  "profile",
  "voice-recorder",
  "audio-library",
];

const CAREGIVER_ONLY_ROUTES: AppRoute[] = [
  "patients",
  "network",
  "memories",
  "voice-recorder",
];

const PATIENT_ONLY_ROUTES: AppRoute[] = [
  "memory-lane",
  "people",
  "awareness",
  "conversation",
  "audio-library",
];

function defaultRouteForUser(_loggedInUser: User): AppRoute {
  return "home";
}

export function App() {
  const { user, activePatient, initializing, logout } = useAuth();
  const [route, setRoute] = useState<AppRoute>("landing");

  const resolvedRoute: AppRoute = (() => {
    if (!user && PRIVATE_ROUTES.includes(route)) {
      return "login";
    }
    if (user?.role === "patient" && CAREGIVER_ONLY_ROUTES.includes(route)) {
      return "home";
    }
    if (user && user.role !== "patient" && PATIENT_ONLY_ROUTES.includes(route)) {
      return "home";
    }
    return route;
  })();

  const handleAuthSuccess = (loggedInUser: User) => {
    setRoute(defaultRouteForUser(loggedInUser));
  };

  const handleLogout = async () => {
    await logout();
    setRoute("login");
  };

  const allAuthenticatedNav: Array<{
    id: AppRoute;
    label: string;
    icon: typeof Users;
    caregiverOnly?: boolean;
    patientOnly?: boolean;
  }> = [
    { id: "home", label: "Home", icon: Home },
    { id: "memory-lane", label: "Memory Lane", icon: Clock, patientOnly: true },
    { id: "conversation", label: "Talk", icon: MessageCircleHeart, patientOnly: true },
    { id: "companion", label: "Companion", icon: CalendarClock },
    { id: "people", label: "People", icon: ScanFace, patientOnly: true },
    { id: "awareness", label: "Awareness", icon: Eye, patientOnly: true },
    { id: "patients", label: "Patients", icon: Users, caregiverOnly: true },
    { id: "network", label: "Network", icon: HeartHandshake, caregiverOnly: true },
    { id: "memories", label: "Manage", icon: BookHeart, caregiverOnly: true },
    { id: "voice-recorder", label: "Record", icon: Mic, caregiverOnly: true },
    { id: "audio-library", label: "Listen", icon: Volume2, patientOnly: true },
    { id: "permissions", label: "Permissions", icon: ShieldCheck },
    { id: "profile", label: "Profile", icon: UserIcon },
  ];

  const navItems: Array<{ id: AppRoute; label: string; icon: typeof Users }> = user
    ? allAuthenticatedNav.filter((item) =>
        user.role === "patient"
          ? !item.caregiverOnly
          : !item.patientOnly,
      )
    : [
        { id: "login", label: "Sign In", icon: LogIn },
        { id: "register", label: "Register", icon: UserPlus },
      ];

  return (
    <div className="min-h-screen bg-slate-50 text-slate-900">
      <header className="sticky top-0 z-40 border-b border-slate-200 bg-white/95 shadow-sm backdrop-blur">
        <div className="mx-auto flex max-w-[1440px] flex-wrap items-center justify-between gap-4 px-5 py-3 sm:px-8">
          <button
            type="button"
            onClick={() => setRoute("landing")}
            className="flex items-center gap-3 text-left"
          >
            <div className="flex h-11 w-11 items-center justify-center rounded-2xl bg-sky-50 ring-1 ring-sky-200">
              <span className="text-xl font-bold text-sky-700" aria-hidden="true">
                M
              </span>
            </div>
            <div>
              <h1 className="text-lg font-bold tracking-tight text-slate-900">{env.appName}</h1>
              <p className="text-xs text-slate-600">
                {activePatient
                  ? `Active Patient: ${activePatient.display_name}`
                  : user
                    ? `${user.full_name} (${user.role})`
                    : "Cognitive Memory Companion"}
              </p>
            </div>
          </button>

          <nav aria-label="Primary navigation" className="order-3 flex w-full gap-2 overflow-x-auto pb-1 md:order-none md:w-auto md:max-w-[72%]">
            {navItems.map((item) => {
              const Icon = item.icon;
              const isActive = resolvedRoute === item.id;
              return (
                <button
                  key={item.id}
                  type="button"
                  onClick={() => setRoute(item.id)}
                  className={`inline-flex min-h-11 items-center gap-2 rounded-xl px-4 py-2 text-sm font-semibold transition ${
                    isActive
                      ? "bg-sky-700 text-white shadow-sm"
                      : "border border-slate-200 bg-white text-slate-700 hover:border-sky-300 hover:bg-sky-50"
                  }`}
                >
                  <Icon className="h-4 w-4" aria-hidden="true" />
                  <span>{item.label}</span>
                </button>
              );
            })}
            {user && (
              <button
                type="button"
                onClick={() => void handleLogout()}
                className="inline-flex min-h-11 shrink-0 items-center gap-2 rounded-xl border border-slate-200 bg-white px-4 py-2 text-sm font-semibold text-slate-700 transition hover:border-rose-300 hover:text-rose-700"
              >
                <LogOut className="h-4 w-4" aria-hidden="true" />
                <span>Sign Out</span>
              </button>
            )}
          </nav>
        </div>
      </header>

      <main className="mx-auto max-w-[1440px] px-5 py-7 sm:px-8 lg:py-10">
        {initializing ? (
          <div className="rounded-3xl border border-navy-700/70 bg-navy-850/80 p-10 text-center text-slate-300">
            Loading Masthishq session...
          </div>
        ) : resolvedRoute === "login" ? (
          <LoginPage
            onSuccess={handleAuthSuccess}
            onNavigateRegister={() => setRoute("register")}
            onBack={() => setRoute("landing")}
          />
        ) : resolvedRoute === "register" ? (
          <RegisterPage
            onSuccess={handleAuthSuccess}
            onNavigateLogin={() => setRoute("login")}
            onBack={() => setRoute("landing")}
          />
        ) : resolvedRoute === "patients" ? (
          <PatientSelectionPage onSelectPatient={() => setRoute("home")} />
        ) : resolvedRoute === "home" ? (
          user?.role === "patient" ? (
            <PatientHomePage setRoute={setRoute} />
          ) : (
            <CaregiverDashboardPage setRoute={setRoute} />
          )
        ) : resolvedRoute === "memory-lane" ? (
          <MemoryLanePage />
        ) : resolvedRoute === "people" ? (
          <PeopleMemoryPage />
        ) : resolvedRoute === "awareness" ? (
          <AwarenessPage />
        ) : resolvedRoute === "companion" ? (
          <CompanionPage />
        ) : resolvedRoute === "conversation" ? (
          <ConversationPage />
        ) : resolvedRoute === "network" ? (
          <CaregiverNetworkPage />
        ) : resolvedRoute === "voice-recorder" ? (
          <VoiceRecorderPage />
        ) : resolvedRoute === "audio-library" ? (
          <AudioLibraryPage />
        ) : resolvedRoute === "memories" ? (
          <MemoriesPage />
        ) : resolvedRoute === "permissions" ? (
          <PermissionsPage />
        ) : resolvedRoute === "profile" ? (
          <ProfilePage />
        ) : (
          <LandingPage
            isAuthenticated={Boolean(user)}
            onNavigateLogin={() => setRoute("login")}
            onNavigateRegister={() => setRoute("register")}
            onEnterWorkspace={() =>
              setRoute(user ? defaultRouteForUser(user) : "login")
            }
          />
        )}
      </main>
    </div>
  );
}

export default App;
