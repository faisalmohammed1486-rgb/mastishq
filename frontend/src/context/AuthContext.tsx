import { createContext, useCallback, useContext, useEffect, useState } from "react";
import type { ReactNode } from "react";
import { loadStoredTokens, saveStoredTokens } from "../services/apiClient";
import {
  fetchCurrentUser,
  loginUser,
  logoutUser,
  registerUser,
  type LoginPayload,
  type RegisterPayload,
} from "../services/auth";
import { listPatients } from "../services/patients";
import type { Patient, User } from "../types/api";

interface AuthContextValue {
  user: User | null;
  patients: Patient[];
  activePatient: Patient | null;
  initializing: boolean;
  setActivePatientId: (patientId: string) => void;
  refreshPatients: () => Promise<void>;
  refreshUser: () => Promise<void>;
  login: (payload: LoginPayload) => Promise<void>;
  register: (payload: RegisterPayload) => Promise<void>;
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

  useEffect(() => {
    const init = async () => {
      const tokens = loadStoredTokens();
      if (!tokens?.access_token) {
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
    async (payload: LoginPayload) => {
      const response = await loginUser(payload);
      saveStoredTokens(response.tokens);
      setUser(response.user);
      await refreshPatients();
    },
    [refreshPatients],
  );

  const register = useCallback(
    async (payload: RegisterPayload) => {
      const response = await registerUser(payload);
      saveStoredTokens(response.tokens);
      setUser(response.user);
      await refreshPatients();
    },
    [refreshPatients],
  );

  const logout = useCallback(async () => {
    const tokens = loadStoredTokens();
    try {
      if (tokens?.refresh_token) {
        await logoutUser(tokens.refresh_token);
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
