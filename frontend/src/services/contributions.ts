import { apiFetch } from "./apiClient";
import type {
  CaregiverDashboard,
  CaregiverInvitation,
  CaregiverRelationship,
  ContributionItem,
  PermissionLevel,
  VoiceContribution,
} from "../types/api";

export async function fetchCaregiverDashboard(
  patientId: string,
): Promise<CaregiverDashboard> {
  return apiFetch<CaregiverDashboard>(`/patients/${patientId}/contributions/dashboard`);
}

export async function listMyInvitations(): Promise<CaregiverInvitation[]> {
  return apiFetch<CaregiverInvitation[]>("/invitations/mine");
}

export async function createPatientInvitation(
  patientId: string,
  payload: {
    invitee_email: string;
    invitee_name?: string | null;
    relationship_label: string;
    permission_level: PermissionLevel;
    can_manage_memories: boolean;
    can_manage_consents: boolean;
    expires_in_hours?: number;
    note?: string | null;
  },
): Promise<CaregiverInvitation> {
  return apiFetch<CaregiverInvitation>(`/patients/${patientId}/invitations`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export async function acceptInvitation(invitationId: string): Promise<CaregiverInvitation> {
  return apiFetch<CaregiverInvitation>(`/invitations/${invitationId}/accept`, {
    method: "POST",
  });
}

export async function rejectInvitation(invitationId: string): Promise<CaregiverInvitation> {
  return apiFetch<CaregiverInvitation>(`/invitations/${invitationId}/reject`, {
    method: "POST",
  });
}

export async function revokePatientInvitation(
  patientId: string,
  invitationId: string,
): Promise<CaregiverInvitation> {
  return apiFetch<CaregiverInvitation>(
    `/patients/${patientId}/invitations/${invitationId}/revoke`,
    { method: "POST" },
  );
}

export async function revokeCaregiverAccess(
  patientId: string,
  relationshipId: string,
): Promise<CaregiverRelationship> {
  return apiFetch<CaregiverRelationship>(
    `/patients/${patientId}/caregivers/${relationshipId}/revoke`,
    { method: "POST" },
  );
}

export async function createContribution(
  patientId: string,
  payload: {
    title: string;
    description: string;
    category_slug: string;
    event_date?: string | null;
    event_year?: number | null;
    approximate_date_label?: string | null;
    event_group?: string | null;
    related_people_names: string[];
    submit_immediately: boolean;
  },
): Promise<ContributionItem> {
  return apiFetch<ContributionItem>(`/patients/${patientId}/contributions`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export async function submitContribution(
  patientId: string,
  memoryId: string,
): Promise<ContributionItem> {
  return apiFetch<ContributionItem>(
    `/patients/${patientId}/contributions/${memoryId}/submit`,
    { method: "POST" },
  );
}

export async function beginContributionReview(
  patientId: string,
  memoryId: string,
): Promise<ContributionItem> {
  return apiFetch<ContributionItem>(
    `/patients/${patientId}/contributions/${memoryId}/begin-review`,
    { method: "POST" },
  );
}

export async function reviewContribution(
  patientId: string,
  memoryId: string,
  payload: {
    decision: "pending_review" | "approved" | "rejected";
    review_notes?: string | null;
    rejection_reason?: string | null;
  },
): Promise<ContributionItem> {
  return apiFetch<ContributionItem>(
    `/patients/${patientId}/contributions/${memoryId}/review`,
    {
      method: "POST",
      body: JSON.stringify(payload),
    },
  );
}

export async function uploadVoiceMessage(
  patientId: string,
  payload: {
    file: File;
    title: string;
    transcript?: string;
    memoryId?: string;
  },
): Promise<VoiceContribution> {
  const form = new FormData();
  form.append("audio", payload.file);
  form.append("title", payload.title);
  if (payload.transcript) {
    form.append("transcript", payload.transcript);
  }
  if (payload.memoryId) {
    form.append("memory_id", payload.memoryId);
  }
  return apiFetch<VoiceContribution>(
    `/patients/${patientId}/contributions/voice-messages`,
    {
      method: "POST",
      body: form,
    },
  );
}
