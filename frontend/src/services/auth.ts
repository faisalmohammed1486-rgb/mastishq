import { apiFetch } from "./apiClient";
import type { AuthResponse, User, UserRole } from "../types/api";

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

export function logoutUser(refreshToken: string): Promise<void> {
  return apiFetch<void>("/auth/logout", {
    method: "POST",
    body: JSON.stringify({ refresh_token: refreshToken }),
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
