import { createContext, useCallback, useContext, useEffect, useState } from "react";
import type { ReactNode } from "react";
import { env } from "../config/env";
import { loadStoredTokens, saveStoredTokens } from "../services/apiClient";
import {
  completeGoogleSignIn,
  fetchCurrentUser,
  googleSignIn,
  loginUser,
  logoutUser,
  registerUser,
  type GoogleAuthPayload,
  type GoogleCompletePayload,
  type LoginPayload,
  type RegisterPayload,
} from "../services/auth";
import { listPatients } from "../services/patients";
import type { GoogleAuthResponse, Patient, TokenPair, User } from "../types/api";

interface AuthContextValue {
  user: User | null;
  patients: Patient[];
  activePatient: Patient | null;
  initializing: boolean;
  setActivePatientId: (patientId: string) => void;
  refreshPatients: () => Promise<void>;
  refreshUser: () => Promise<void>;
  login: (payload: LoginPayload) => Promise<User>;
  register: (payload: RegisterPayload) => Promise<User>;
  loginWithGoogle: (payload: GoogleAuthPayload) => Promise<GoogleAuthResponse>;
  completeGoogleOnboarding: (payload: GoogleCompletePayload) => Promise<User>;
  logout: () => Promise<void>;
}

const AuthContext = createContext<AuthContextValue | null>(null);
const ACTIVE_PATIENT_KEY = "masthishq_active_patient_id";

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<User | null>(null);
  const [patients, setPatients] = useState<Patient[]>([]);
  const [activePatientId, setActivePatientIdState] = useState<string | null>(() =>
    localStorage.getItem(ACTIVE_PATIENT_KEY),
  );
  const [initializing, setInitializing] = useState<boolean>(true);

  const setActivePatientId = useCallback((patientId: string) => {
    setActivePatientIdState(patientId);
    localStorage.setItem(ACTIVE_PATIENT_KEY, patientId);
  }, []);

  const refreshPatients = useCallback(async () => {
    const accessible = await listPatients();
    setPatients(accessible);
    if (accessible.length > 0) {
      setActivePatientIdState((prev) => {
        const stillExists = prev && accessible.some((p) => p.id === prev);
        const chosen = stillExists ? prev : accessible[0].id;
        localStorage.setItem(ACTIVE_PATIENT_KEY, chosen);
        return chosen;
      });
    } else {
      setActivePatientIdState(null);
      localStorage.removeItem(ACTIVE_PATIENT_KEY);
    }
  }, []);

  const refreshUser = useCallback(async () => {
    const me = await fetchCurrentUser();
    setUser(me);
    await refreshPatients();
  }, [refreshPatients]);

  const applyAuthenticatedSession = useCallback(
    async (tokens: TokenPair, nextUser: User): Promise<User> => {
      if (env.useCookieAuth) {
        saveStoredTokens(null);
      } else {
        saveStoredTokens(tokens);
      }
      setUser(nextUser);
      await refreshPatients();
      return nextUser;
    },
    [refreshPatients],
  );

  useEffect(() => {
    const init = async () => {
      const tokens = loadStoredTokens();
      if (!tokens?.access_token && !env.useCookieAuth) {
        setInitializing(false);
        return;
      }
      try {
        await refreshUser();
      } catch {
        saveStoredTokens(null);
        setUser(null);
        setPatients([]);
      } finally {
        setInitializing(false);
      }
    };
    void init();
  }, [refreshUser]);

  const login = useCallback(
    async (payload: LoginPayload): Promise<User> => {
      const response = await loginUser(payload);
      return applyAuthenticatedSession(response.tokens, response.user);
    },
    [applyAuthenticatedSession],
  );

  const register = useCallback(
    async (payload: RegisterPayload): Promise<User> => {
      const response = await registerUser(payload);
      return applyAuthenticatedSession(response.tokens, response.user);
    },
    [applyAuthenticatedSession],
  );

  const loginWithGoogle = useCallback(
    async (payload: GoogleAuthPayload): Promise<GoogleAuthResponse> => {
      const response = await googleSignIn(payload);
      if (response.status === "authenticated" && response.tokens && response.user) {
        await applyAuthenticatedSession(response.tokens, response.user);
      }
      return response;
    },
    [applyAuthenticatedSession],
  );

  const completeGoogleOnboarding = useCallback(
    async (payload: GoogleCompletePayload): Promise<User> => {
      const response = await completeGoogleSignIn(payload);
      return applyAuthenticatedSession(response.tokens, response.user);
    },
    [applyAuthenticatedSession],
  );

  const logout = useCallback(async () => {
    const tokens = loadStoredTokens();
    try {
      if (tokens?.refresh_token || env.useCookieAuth) {
        await logoutUser(tokens?.refresh_token);
      }
    } finally {
      saveStoredTokens(null);
      localStorage.removeItem(ACTIVE_PATIENT_KEY);
      setUser(null);
      setPatients([]);
      setActivePatientIdState(null);
    }
  }, []);

  const activePatient =
    patients.find((p) => p.id === activePatientId) ?? (patients[0] || null);

  return (
    <AuthContext.Provider
      value={{
        user,
        patients,
        activePatient,
        initializing,
        setActivePatientId,
        refreshPatients,
        refreshUser,
        login,
        register,
        loginWithGoogle,
        completeGoogleOnboarding,
        logout,
      }}
    >
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth(): AuthContextValue {
  const ctx = useContext(AuthContext);
  if (!ctx) {
    throw new Error("useAuth must be used inside AuthProvider");
  }
  return ctx;
}
