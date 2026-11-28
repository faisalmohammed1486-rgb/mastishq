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

function defaultRouteForUser(loggedInUser: User): AppRoute {
  return loggedInUser.role === "patient" ? "home" : "patients";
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
  }> = [
    { id: "home", label: "Home", icon: Home },
    { id: "memory-lane", label: "Memory Lane", icon: Clock },
    { id: "conversation", label: "Talk", icon: MessageCircleHeart },
    { id: "companion", label: "Companion", icon: CalendarClock },
    { id: "people", label: "People", icon: ScanFace },
    { id: "awareness", label: "Awareness", icon: Eye },
    { id: "patients", label: "Patients", icon: Users, caregiverOnly: true },
    { id: "network", label: "Network", icon: HeartHandshake, caregiverOnly: true },
    { id: "memories", label: "Manage", icon: BookHeart, caregiverOnly: true },
    { id: "voice-recorder", label: "Record", icon: Mic, caregiverOnly: true },
    { id: "audio-library", label: "Listen", icon: Volume2 },
    { id: "permissions", label: "Permissions", icon: ShieldCheck },
    { id: "profile", label: "Profile", icon: UserIcon },
  ];

  const navItems: Array<{ id: AppRoute; label: string; icon: typeof Users }> = user
    ? allAuthenticatedNav.filter(
        (item) => !(user.role === "patient" && item.caregiverOnly),
      )
    : [
        { id: "login", label: "Sign In", icon: LogIn },
        { id: "register", label: "Register", icon: UserPlus },
      ];

  return (
    <div className="min-h-screen bg-gradient-to-b from-navy-950 via-navy-900 to-navy-850 text-slate-100">
      <header className="border-b border-navy-700/70 bg-navy-950/85 backdrop-blur">
        <div className="mx-auto flex max-w-6xl flex-wrap items-center justify-between gap-4 px-5 py-4 sm:px-8">
          <button
            type="button"
            onClick={() => setRoute("landing")}
            className="flex items-center gap-3 text-left"
          >
            <div className="flex h-11 w-11 items-center justify-center rounded-xl bg-violet-500/20 ring-1 ring-violet-400/40">
              <span className="text-xl font-bold text-violet-200" aria-hidden="true">
                M
              </span>
            </div>
            <div>
              <h1 className="text-lg font-bold tracking-tight text-white">{env.appName}</h1>
              <p className="text-xs text-violet-200/85">
                {activePatient
                  ? `Active Patient: ${activePatient.display_name}`
                  : user
                    ? `${user.full_name} (${user.role})`
                    : "Cognitive Memory Companion"}
              </p>
            </div>
          </button>

          <nav aria-label="Primary navigation" className="flex flex-wrap items-center gap-2">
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
                      ? "bg-violet-500 text-white shadow-md shadow-violet-950/50"
                      : "border border-navy-700/80 bg-navy-900/70 text-slate-200 hover:border-violet-400/45 hover:text-white"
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
                className="inline-flex min-h-11 items-center gap-2 rounded-xl border border-navy-700/80 bg-navy-900/70 px-4 py-2 text-sm font-semibold text-slate-200 transition hover:border-rose-400/50 hover:text-rose-200"
              >
                <LogOut className="h-4 w-4" aria-hidden="true" />
                <span>Sign Out</span>
              </button>
            )}
          </nav>
        </div>
      </header>

      <main className="mx-auto max-w-6xl px-5 py-8 sm:px-8">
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
          <PatientHomePage setRoute={setRoute} />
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
