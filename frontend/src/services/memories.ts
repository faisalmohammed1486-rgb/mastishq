import { env } from "../config/env";
import { apiFetch, loadStoredTokens } from "./apiClient";
import type {
  MemoryCategory,
  MemoryImage,
  MemoryNarrationResponse,
  MemoryRecord,
  MemorySearchResponse,
  TimelineResponse,
} from "../types/api";

export interface CreateMemoryPayload {
  title: string;
  description: string;
  category_slug: string;
  event_date?: string | null;
  event_year?: number | null;
  date_precision?: "exact" | "approximate" | "unknown";
  approximate_date_label?: string | null;
  event_group?: string | null;
  related_people_names: string[];
  family_member_ids?: string[];
}

export interface UpdateMemoryPayload {
  title?: string;
  description?: string;
  category_slug?: string;
  event_date?: string | null;
  event_year?: number | null;
  approximate_date_label?: string | null;
  event_group?: string | null;
  related_people_names?: string[];
}

export interface SearchMemoryParams {
  q?: string;
  mode?: "hybrid" | "semantic" | "keyword";
  category?: string;
  person?: string;
  date_from?: string;
  date_to?: string;
  include_unverified?: boolean;
}

export interface TimelineParams {
  group_by?: "year" | "event" | "chronological";
  order?: "desc" | "asc";
  q?: string;
  category?: string;
  person?: string;
  year?: number;
  include_unknown_dates?: boolean;
  include_unverified?: boolean;
}

export function listMemoryCategories(): Promise<MemoryCategory[]> {
  return apiFetch<MemoryCategory[]>("/memory-categories", { method: "GET", auth: false });
}

export function listMemories(patientId: string): Promise<MemoryRecord[]> {
  return apiFetch<MemoryRecord[]>(`/patients/${patientId}/memories`, { method: "GET" });
}

export function fetchPatientTimeline(
  patientId: string,
  params: TimelineParams = {},
): Promise<TimelineResponse> {
  const qs = new URLSearchParams();
  if (params.group_by) qs.set("group_by", params.group_by);
  if (params.order) qs.set("order", params.order);
  if (params.q) qs.set("q", params.q);
  if (params.category) qs.set("category", params.category);
  if (params.person) qs.set("person", params.person);
  if (params.year !== undefined) qs.set("year", String(params.year));
  if (params.include_unknown_dates !== undefined) {
    qs.set("include_unknown_dates", String(params.include_unknown_dates));
  }
  if (params.include_unverified !== undefined) {
    qs.set("include_unverified", String(params.include_unverified));
  }
  return apiFetch<TimelineResponse>(`/patients/${patientId}/timeline?${qs.toString()}`, {
    method: "GET",
  });
}

export function searchMemories(
  patientId: string,
  params: SearchMemoryParams,
): Promise<MemorySearchResponse> {
  const qs = new URLSearchParams();
  if (params.q) qs.set("q", params.q);
  if (params.mode) qs.set("mode", params.mode);
  if (params.category) qs.set("category", params.category);
  if (params.person) qs.set("person", params.person);
  if (params.date_from) qs.set("date_from", params.date_from);
  if (params.date_to) qs.set("date_to", params.date_to);
  if (params.include_unverified !== undefined) {
    qs.set("include_unverified", String(params.include_unverified));
  }
  return apiFetch<MemorySearchResponse>(
    `/patients/${patientId}/memories/search?${qs.toString()}`,
    { method: "GET" },
  );
}

export function createMemory(
  patientId: string,
  payload: CreateMemoryPayload,
): Promise<MemoryRecord> {
  return apiFetch<MemoryRecord>(`/patients/${patientId}/memories`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function updateMemory(
  patientId: string,
  memoryId: string,
  payload: UpdateMemoryPayload,
): Promise<MemoryRecord> {
  return apiFetch<MemoryRecord>(`/patients/${patientId}/memories/${memoryId}`, {
    method: "PATCH",
    body: JSON.stringify(payload),
  });
}

export function verifyMemory(
  patientId: string,
  memoryId: string,
  verification_status: "verified" | "rejected" | "pending",
): Promise<MemoryRecord> {
  return apiFetch<MemoryRecord>(`/patients/${patientId}/memories/${memoryId}/verify`, {
    method: "POST",
    body: JSON.stringify({ verification_status }),
  });
}

export function narrateMemory(
  patientId: string,
  memoryId: string,
): Promise<MemoryNarrationResponse> {
  return apiFetch<MemoryNarrationResponse>(
    `/patients/${patientId}/memories/${memoryId}/narrate`,
    { method: "POST" },
  );
}

export function deleteMemory(patientId: string, memoryId: string): Promise<void> {
  return apiFetch<void>(`/patients/${patientId}/memories/${memoryId}`, {
    method: "DELETE",
  });
}

export function uploadMemoryImage(
  patientId: string,
  memoryId: string,
  file: File,
  caption?: string,
): Promise<MemoryImage> {
  const form = new FormData();
  form.append("file", file);
  if (caption) {
    form.append("caption", caption);
  }
  return apiFetch<MemoryImage>(`/patients/${patientId}/memories/${memoryId}/images`, {
    method: "POST",
    body: form,
  });
}

export function listPhotographs(patientId: string): Promise<MemoryImage[]> {
  return apiFetch<MemoryImage[]>(`/patients/${patientId}/photographs`, { method: "GET" });
}

export function uploadPhotograph(
  patientId: string,
  payload: {
    file: File;
    memoryId?: string;
    caption?: string;
    description?: string;
    takenDate?: string;
    takenDateLabel?: string;
    familyMemberIds?: string[];
  },
): Promise<MemoryImage> {
  const form = new FormData();
  form.append("file", payload.file);
  if (payload.memoryId) form.append("memory_id", payload.memoryId);
  if (payload.caption) form.append("caption", payload.caption);
  if (payload.description) form.append("description", payload.description);
  if (payload.takenDate) form.append("taken_date", payload.takenDate);
  if (payload.takenDateLabel) form.append("taken_date_label", payload.takenDateLabel);
  if (payload.familyMemberIds && payload.familyMemberIds.length > 0) {
    form.append("family_member_ids", payload.familyMemberIds.join(","));
  }
  return apiFetch<MemoryImage>(`/patients/${patientId}/photographs`, {
    method: "POST",
    body: form,
  });
}

export function linkPhotographToMemory(
  patientId: string,
  imageId: string,
  memoryId: string,
): Promise<MemoryImage> {
  return apiFetch<MemoryImage>(`/patients/${patientId}/photographs/${imageId}/link`, {
    method: "POST",
    body: JSON.stringify({ memory_id: memoryId }),
  });
}

export async function fetchAuthorizedImageUrl(
  patientId: string,
  memoryId: string | null,
  imageId: string,
): Promise<string> {
  const tokens = loadStoredTokens();
  const path = memoryId
    ? `/api/v1/patients/${patientId}/memories/${memoryId}/images/${imageId}`
    : `/api/v1/patients/${patientId}/photographs/${imageId}`;
  const response = await fetch(`${env.apiBaseUrl}${path}`, {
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

export async function uploadMemoryPhotograph(
  patientId: string,
  file: File,
  metadata?: {
    caption?: string;
    event_date?: string;
    description?: string;
    memory_id?: string;
  },
): Promise<MemoryImage> {
  const form = new FormData();
  form.append("file", file);
  if (metadata?.caption) form.append("caption", metadata.caption);
  if (metadata?.event_date) form.append("event_date", metadata.event_date);
  if (metadata?.description) form.append("description", metadata.description);
  if (metadata?.memory_id) form.append("memory_id", metadata.memory_id);
  const tokens = loadStoredTokens();
  const response = await fetch(
    `${env.apiBaseUrl}/api/v1/patients/${patientId}/photographs`,
    {
      method: "POST",
      credentials: "include",
      headers: tokens?.access_token
        ? { Authorization: `Bearer ${tokens.access_token}` }
        : undefined,
      body: form,
    },
  );
  if (!response.ok) {
    const err = await response.json().catch(() => ({}));
    throw new Error(
      (err as { detail?: string }).detail ?? "Photo upload failed",
    );
  }
  return response.json() as Promise<MemoryImage>;
}
