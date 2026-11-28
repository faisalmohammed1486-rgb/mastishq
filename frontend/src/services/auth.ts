import { apiFetch } from "./apiClient";
import type { AuthResponse, GoogleAuthResponse, User, UserRole } from "../types/api";

export interface RegisterPayload {
  email: string;
  password: string;
  full_name: string;
  role: UserRole;
  relationship_title?: string;
  phone_number?: string;
}

export interface LoginPayload {
  email: string;
  password: string;
}

export interface GoogleAuthPayload {
  id_token: string;
  role?: UserRole;
  relationship_title?: string;
  phone_number?: string;
}

export interface GoogleCompletePayload {
  setup_token: string;
  role: UserRole;
  relationship_title?: string;
  phone_number?: string;
}

export interface UpdateProfilePayload {
  full_name?: string;
  relationship_title?: string;
  phone_number?: string;
  organization?: string;
}

export function registerUser(payload: RegisterPayload): Promise<AuthResponse> {
  return apiFetch<AuthResponse>("/auth/register", {
    method: "POST",
    auth: false,
    body: JSON.stringify(payload),
  });
}

export function loginUser(payload: LoginPayload): Promise<AuthResponse> {
  return apiFetch<AuthResponse>("/auth/login", {
    method: "POST",
    auth: false,
    body: JSON.stringify(payload),
  });
}

export function googleSignIn(payload: GoogleAuthPayload): Promise<GoogleAuthResponse> {
  return apiFetch<GoogleAuthResponse>("/auth/google", {
    method: "POST",
    auth: false,
    body: JSON.stringify(payload),
  });
}

export function completeGoogleSignIn(payload: GoogleCompletePayload): Promise<AuthResponse> {
  return apiFetch<AuthResponse>("/auth/google/complete", {
    method: "POST",
    auth: false,
    body: JSON.stringify(payload),
  });
}

export function logoutUser(refreshToken?: string): Promise<void> {
  return apiFetch<void>("/auth/logout", {
    method: "POST",
    body: refreshToken ? JSON.stringify({ refresh_token: refreshToken }) : undefined,
  });
}

export function fetchCurrentUser(): Promise<User> {
  return apiFetch<User>("/auth/me", { method: "GET" });
}

export function updateCurrentUser(payload: UpdateProfilePayload): Promise<User> {
  return apiFetch<User>("/auth/me", {
    method: "PATCH",
    body: JSON.stringify(payload),
  });
}
