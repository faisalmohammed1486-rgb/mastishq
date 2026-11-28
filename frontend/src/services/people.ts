import { env } from "../config/env";
import { apiFetch, loadStoredTokens } from "./apiClient";
import type { ConsentStatus, PersonProfile, RecognitionResponse } from "../types/api";

export function listPeople(patientId: string): Promise<PersonProfile[]> {
  return apiFetch<PersonProfile[]>(`/patients/${patientId}/people`, { method: "GET" });
}

export function updatePersonEnrollmentConsent(
  patientId: string,
  personId: string,
  status: ConsentStatus,
): Promise<PersonProfile> {
  return apiFetch<PersonProfile>(`/patients/${patientId}/people/${personId}/consent`, {
    method: "PUT",
    body: JSON.stringify({ status }),
  });
}

export function verifyPerson(
  patientId: string,
  personId: string,
  verification_status: "verified" | "rejected" | "pending",
): Promise<PersonProfile> {
  return apiFetch<PersonProfile>(`/patients/${patientId}/people/${personId}/verify`, {
    method: "POST",
    body: JSON.stringify({ verification_status }),
  });
}

export function enrollPersonPhotos(
  patientId: string,
  personId: string,
  files: File[],
): Promise<PersonProfile> {
  const form = new FormData();
  for (const file of files) {
    form.append("files", file);
  }
  return apiFetch<PersonProfile>(`/patients/${patientId}/people/${personId}/enroll`, {
    method: "POST",
    body: form,
  });
}

export function deletePersonBiometrics(
  patientId: string,
  personId: string,
): Promise<PersonProfile> {
  return apiFetch<PersonProfile>(`/patients/${patientId}/people/${personId}/biometrics`, {
    method: "DELETE",
  });
}

export function recognizeCameraFrame(
  patientId: string,
  frameBlob: Blob,
  filename = "camera_frame.jpg",
): Promise<RecognitionResponse> {
  const form = new FormData();
  form.append("frame", frameBlob, filename);
  return apiFetch<RecognitionResponse>(`/patients/${patientId}/people/recognize`, {
    method: "POST",
    body: form,
  });
}

export function getNewPersonIntroduction(
  result: Pick<RecognitionResponse, "status" | "introduction"> & {
    person: Pick<PersonProfile, "id"> | null;
  },
  previousPersonId: string | null,
): string | null {
  if (
    result.status !== "recognized" ||
    !result.person ||
    result.person.id === previousPersonId
  ) {
    return null;
  }
  return result.introduction;
}

export async function fetchAuthorizedPathBlobUrl(apiPath: string): Promise<string> {
  const tokens = loadStoredTokens();
  const response = await fetch(`${env.apiBaseUrl}${apiPath}`, {
    credentials: "include",
    headers: tokens?.access_token
      ? { Authorization: `Bearer ${tokens.access_token}` }
      : undefined,
  });
  if (!response.ok) {
    throw new Error("Unable to load authorized image");
  }
  const blob = await response.blob();
  return URL.createObjectURL(blob);
}
