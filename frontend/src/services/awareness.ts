import { apiFetch } from "./apiClient";
import type { EnvironmentalAwarenessResponse } from "../types/api";

export function analyzeEnvironmentFrame(
  patientId: string,
  frameBlob: Blob,
  includeCrops = false,
  filename = "environment_frame.jpg",
): Promise<EnvironmentalAwarenessResponse> {
  const form = new FormData();
  form.append("frame", frameBlob, filename);
  form.append("include_crops", String(includeCrops));
  return apiFetch<EnvironmentalAwarenessResponse>(`/patients/${patientId}/awareness/analyze`, {
    method: "POST",
    body: form,
  });
}
