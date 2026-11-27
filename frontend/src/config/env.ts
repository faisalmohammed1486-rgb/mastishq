const metaEnv = (import.meta as unknown as { env?: Record<string, string | undefined> }).env;

export const env = {
  appName: metaEnv?.VITE_APP_NAME || "Masthishq",
  apiBaseUrl: (metaEnv?.VITE_API_BASE_URL || "http://localhost:8000").replace(/\/$/, ""),
} as const;
