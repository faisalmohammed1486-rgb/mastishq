import { env } from "../config/env";
import type { TokenPair } from "../types/api";

const STORAGE_KEY = "masthishq_tokens";
const DEFAULT_TIMEOUT_MS = 15000;

async function fetchWithTimeout(
  input: string,
  init: RequestInit,
  timeoutMs: number = DEFAULT_TIMEOUT_MS,
): Promise<Response> {
  if (typeof navigator !== "undefined" && navigator.onLine === false) {
    throw new Error("You appear to be offline. Please check your connection and try again.");
  }
  const controller = new AbortController();
  const externalSignal = init.signal;
  const onExternalAbort = () => controller.abort();
  if (externalSignal) {
    if (externalSignal.aborted) {
      controller.abort();
    } else {
      externalSignal.addEventListener("abort", onExternalAbort, { once: true });
    }
  }
  const timer = setTimeout(() => controller.abort(), timeoutMs);
  try {
    return await fetch(input, { ...init, signal: controller.signal });
  } catch (err) {
    if (err instanceof Error && err.name === "AbortError") {
      throw new Error("Request timed out. Please try again.");
    }
    throw new Error("Unable to reach the Masthishq server. Please check your connection.");
  } finally {
    clearTimeout(timer);
    if (externalSignal) {
      externalSignal.removeEventListener("abort", onExternalAbort);
    }
  }
}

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
  options: RequestInit & { auth?: boolean; timeoutMs?: number } = {},
): Promise<T> {
  const { auth = true, timeoutMs = DEFAULT_TIMEOUT_MS, headers: customHeaders, ...rest } = options;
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

  let response = await fetchWithTimeout(
    `${env.apiBaseUrl}/api/v1${path}`,
    {
      ...rest,
      headers: buildHeaders(tokens?.access_token),
    },
    timeoutMs,
  );

  if (response.status === 401 && auth && tokens?.refresh_token) {
    const refreshResp = await fetchWithTimeout(
      `${env.apiBaseUrl}/api/v1/auth/refresh`,
      {
        method: "POST",
        headers: { "Content-Type": "application/json", Accept: "application/json" },
        body: JSON.stringify({ refresh_token: tokens.refresh_token }),
      },
      timeoutMs,
    );
    if (refreshResp.ok) {
      const nextTokens = (await refreshResp.json()) as TokenPair;
      saveStoredTokens(nextTokens);
      response = await fetchWithTimeout(
        `${env.apiBaseUrl}/api/v1${path}`,
        {
          ...rest,
          headers: buildHeaders(nextTokens.access_token),
        },
        timeoutMs,
      );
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
