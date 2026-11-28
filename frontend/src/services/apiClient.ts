import { env } from "../config/env";
import type { TokenPair } from "../types/api";

const STORAGE_KEY = "masthishq_tokens";
const DEFAULT_TIMEOUT_MS = 15000;

export class ApiError extends Error {
  status: number;
  code: string;
  details: Record<string, unknown>;

  constructor(
    message: string,
    options: { status?: number; code?: string; details?: Record<string, unknown> } = {},
  ) {
    super(message);
    this.name = "ApiError";
    this.status = options.status ?? 0;
    this.code = options.code ?? "unknown_error";
    this.details = options.details ?? {};
  }
}

async function fetchWithTimeout(
  input: string,
  init: RequestInit,
  timeoutMs: number = DEFAULT_TIMEOUT_MS,
): Promise<Response> {
  if (typeof navigator !== "undefined" && navigator.onLine === false) {
    throw new ApiError(
      "You appear to be offline. Please check your connection and try again.",
      { code: "offline" },
    );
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
    return await fetch(input, {
      ...init,
      credentials: init.credentials ?? "include",
      signal: controller.signal,
    });
  } catch (err) {
    if (err instanceof Error && err.name === "AbortError") {
      throw new ApiError("Request timed out. Please try again.", { code: "timeout" });
    }
    throw new ApiError(
      `Cannot reach the Masthishq server at ${env.apiBaseUrl}. Ensure the backend server is running and try again.`,
      { code: "network_error" },
    );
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
    details?: Record<string, unknown>;
  };
  detail?: string;
}

async function parseApiError(response: Response): Promise<ApiError> {
  try {
    const data = (await response.json()) as ApiErrorPayload;
    if (data.error?.message) {
      return new ApiError(data.error.message, {
        status: response.status,
        code: data.error.code ?? `http_${response.status}`,
        details: data.error.details,
      });
    }
    if (typeof data.detail === "string" && data.detail.trim()) {
      return new ApiError(data.detail, {
        status: response.status,
        code: `http_${response.status}`,
      });
    }
  } catch {
    // Ignore non-JSON error bodies
  }
  return new ApiError(`Request failed with status ${response.status}`, {
    status: response.status,
    code: `http_${response.status}`,
  });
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

  if (response.status === 401 && auth && (tokens?.refresh_token || env.useCookieAuth)) {
    const refreshResp = await fetchWithTimeout(
      `${env.apiBaseUrl}/api/v1/auth/refresh`,
      {
        method: "POST",
        headers: { "Content-Type": "application/json", Accept: "application/json" },
        body: tokens?.refresh_token
          ? JSON.stringify({ refresh_token: tokens.refresh_token })
          : undefined,
      },
      timeoutMs,
    );
    if (refreshResp.ok) {
      const nextTokens = (await refreshResp.json()) as TokenPair;
      if (!env.useCookieAuth) {
        saveStoredTokens(nextTokens);
      }
      response = await fetchWithTimeout(
        `${env.apiBaseUrl}/api/v1${path}`,
        {
          ...rest,
          headers: buildHeaders(env.useCookieAuth ? undefined : nextTokens.access_token),
        },
        timeoutMs,
      );
    } else {
      saveStoredTokens(null);
    }
  }

  if (!response.ok) {
    throw await parseApiError(response);
  }

  if (response.status === 204) {
    return undefined as T;
  }

  return (await response.json()) as T;
}
