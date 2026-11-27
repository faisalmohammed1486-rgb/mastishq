import { env } from "../config/env";
import type { TokenPair } from "../types/api";

const STORAGE_KEY = "masthishq_tokens";

export function loadStoredTokens(): TokenPair | null {
  try {
    const raw = localStorage.getItem(STORAGE_KEY);
    return raw ? (JSON.parse(raw) as TokenPair) : null;
  } catch {
    return null;
  }
}

export function saveStoredTokens(tokens: TokenPair | null): void {
  if (!tokens) {
    localStorage.removeItem(STORAGE_KEY);
    return;
  }
  localStorage.setItem(STORAGE_KEY, JSON.stringify(tokens));
}

interface ApiErrorPayload {
  error?: {
    code?: string;
    message?: string;
  };
}

async function parseErrorMessage(response: Response): Promise<string> {
  try {
    const data = (await response.json()) as ApiErrorPayload;
    if (data.error?.message) {
      return data.error.message;
    }
  } catch {
    // Ignore non-JSON error bodies
  }
  return `Request failed with status ${response.status}`;
}

export async function apiFetch<T>(
  path: string,
  options: RequestInit & { auth?: boolean } = {},
): Promise<T> {
  const { auth = true, headers: customHeaders, ...rest } = options;
  const tokens = loadStoredTokens();

  const buildHeaders = (accessToken?: string): Headers => {
    const headers = new Headers(customHeaders);
    if (!headers.has("Accept")) {
      headers.set("Accept", "application/json");
    }
    if (!(rest.body instanceof FormData) && !headers.has("Content-Type") && rest.body) {
      headers.set("Content-Type", "application/json");
    }
    if (auth && accessToken) {
      headers.set("Authorization", `Bearer ${accessToken}`);
    }
    return headers;
  };

  let response = await fetch(`${env.apiBaseUrl}/api/v1${path}`, {
    ...rest,
    headers: buildHeaders(tokens?.access_token),
  });

  if (response.status === 401 && auth && tokens?.refresh_token) {
    const refreshResp = await fetch(`${env.apiBaseUrl}/api/v1/auth/refresh`, {
      method: "POST",
      headers: { "Content-Type": "application/json", Accept: "application/json" },
      body: JSON.stringify({ refresh_token: tokens.refresh_token }),
    });
    if (refreshResp.ok) {
      const nextTokens = (await refreshResp.json()) as TokenPair;
      saveStoredTokens(nextTokens);
      response = await fetch(`${env.apiBaseUrl}/api/v1${path}`, {
        ...rest,
        headers: buildHeaders(nextTokens.access_token),
      });
    } else {
      saveStoredTokens(null);
    }
  }

  if (!response.ok) {
    throw new Error(await parseErrorMessage(response));
  }

  if (response.status === 204) {
    return undefined as T;
  }

  return (await response.json()) as T;
}
