import { env } from "../config/env";
import type { HealthStatus } from "../types/api";

export async function fetchBackendHealth(signal?: AbortSignal): Promise<HealthStatus> {
  const response = await fetch(`${env.apiBaseUrl}/api/v1/health`, {
    method: "GET",
    headers: { Accept: "application/json" },
    signal,
  });

  if (!response.ok) {
    throw new Error(`Health check returned status ${response.status}`);
  }

  return (await response.json()) as HealthStatus;
}
