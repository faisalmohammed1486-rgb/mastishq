/**
 * Phase 08 — Familiar Voice Messages frontend service.
 * All audio is fetched through authorized endpoints; raw URLs are never exposed.
 */

import { env } from "../config/env";
import { apiFetch, loadStoredTokens } from "./apiClient";
import type {
  VoiceMessage,
  VoiceMessageListResponse,
  VoiceMessageUpdate,
} from "../types/api";

const base = (patientId: string) =>
  `/patients/${patientId}/voice-messages`;

export function listVoiceMessages(
  patientId: string,
  availableOnly = false,
): Promise<VoiceMessageListResponse> {
  const qs = availableOnly ? "?available_only=true" : "";
  return apiFetch<VoiceMessageListResponse>(`${base(patientId)}${qs}`, {
    method: "GET",
  });
}

export function getVoiceMessage(
  patientId: string,
  voiceId: string,
): Promise<VoiceMessage> {
  return apiFetch<VoiceMessage>(`${base(patientId)}/${voiceId}`, {
    method: "GET",
  });
}

/** Returns an object URL for playback (must be released with URL.revokeObjectURL). */
export async function fetchVoiceAudioUrl(
  patientId: string,
  voiceId: string,
): Promise<string> {
  const tokens = loadStoredTokens();
  const response = await fetch(
    `${env.apiBaseUrl}/api/v1${base(patientId)}/${voiceId}/audio`,
    {
      credentials: "include",
      headers: tokens?.access_token
        ? { Authorization: `Bearer ${tokens.access_token}` }
        : undefined,
    },
  );
  if (!response.ok) {
    throw new Error("Could not load voice recording.");
  }
  const blob = await response.blob();
  return URL.createObjectURL(blob);
}

export async function uploadVoiceMessage(
  patientId: string,
  file: File,
  metadata: {
    title: string;
    description?: string;
    memory_id?: string;
    family_member_id?: string;
    scheduled_playback_at?: string;
  },
): Promise<VoiceMessage> {
  const tokens = loadStoredTokens();
  const form = new FormData();
  form.append("audio", file);
  form.append("title", metadata.title);
  form.append("consent_acknowledged", "true");
  if (metadata.description) form.append("description", metadata.description);
  if (metadata.memory_id) form.append("memory_id", metadata.memory_id);
  if (metadata.family_member_id)
    form.append("family_member_id", metadata.family_member_id);
  if (metadata.scheduled_playback_at)
    form.append("scheduled_playback_at", metadata.scheduled_playback_at);

  const response = await fetch(
    `${env.apiBaseUrl}/api/v1${base(patientId)}`,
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
      (err as { detail?: string }).detail ?? "Voice upload failed",
    );
  }
  return response.json() as Promise<VoiceMessage>;
}

export function updateVoiceMessage(
  patientId: string,
  voiceId: string,
  payload: VoiceMessageUpdate,
): Promise<VoiceMessage> {
  return apiFetch<VoiceMessage>(`${base(patientId)}/${voiceId}`, {
    method: "PATCH",
    body: JSON.stringify(payload),
  });
}

export function revokeVoiceConsent(
  patientId: string,
  voiceId: string,
): Promise<VoiceMessage> {
  return apiFetch<VoiceMessage>(
    `${base(patientId)}/${voiceId}/revoke-consent`,
    { method: "POST" },
  );
}

export function deleteVoiceMessage(
  patientId: string,
  voiceId: string,
): Promise<void> {
  return apiFetch<void>(`${base(patientId)}/${voiceId}`, {
    method: "DELETE",
  });
}
