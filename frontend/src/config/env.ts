const metaEnv = (import.meta as unknown as { env?: Record<string, string | undefined> }).env;

const rawApiUrl =
  metaEnv?.VITE_API_URL || metaEnv?.VITE_API_BASE_URL || "http://localhost:8000";

export const env = {
  appName: metaEnv?.VITE_APP_NAME || "Masthishq",
  apiBaseUrl: rawApiUrl.replace(/\/$/, ""),
  googleClientId: (metaEnv?.VITE_GOOGLE_CLIENT_ID || "").trim(),
  useCookieAuth: metaEnv?.VITE_USE_COOKIE_AUTH === "true",
} as const;
