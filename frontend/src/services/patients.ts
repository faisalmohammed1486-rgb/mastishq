import { apiFetch } from "./apiClient";
import type {
  AuditLogEntry,
  CaregiverRelationship,
  ConsentRecord,
  ConsentStatus,
  FamilyMember,
  Patient,
  PatientAccessRequest,
  PatientSharingInfo,
  PermissionLevel,
  RelationshipStatus,
} from "../types/api";

export interface CreatePatientPayload {
  display_name: string;
  preferred_name?: string;
  date_of_birth?: string;
  language_preference?: string;
  notes?: string;
  relationship_label?: string;
  patient_user_email?: string;
}

export interface AssignCaregiverPayload {
  caregiver_email: string;
  relationship_label: string;
  permission_level: PermissionLevel;
  can_manage_memories: boolean;
  can_manage_consents: boolean;
}

export interface UpdateCaregiverPayload {
  relationship_label?: string;
  permission_level?: PermissionLevel;
  can_manage_memories?: boolean;
  can_manage_consents?: boolean;
  status?: RelationshipStatus;
}

export function listPatients(): Promise<Patient[]> {
  return apiFetch<Patient[]>("/patients", { method: "GET" });
}

export function createPatient(payload: CreatePatientPayload): Promise<Patient> {
  return apiFetch<Patient>("/patients", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function getPatientSharingInfo(patientId: string): Promise<PatientSharingInfo> {
  return apiFetch<PatientSharingInfo>(`/patients/${patientId}/sharing`, { method: "GET" });
}

export function createPatientAccessRequest(payload: {
  share_code: string;
  relationship_label: string;
}): Promise<PatientAccessRequest> {
  return apiFetch<PatientAccessRequest>("/patients/access-requests", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function listMyPatientAccessRequests(): Promise<PatientAccessRequest[]> {
  return apiFetch<PatientAccessRequest[]>("/patients/access-requests/mine", {
    method: "GET",
  });
}

export function reviewPatientAccessRequest(
  patientId: string,
  requestId: string,
  decision: "approved" | "rejected",
): Promise<PatientAccessRequest> {
  return apiFetch<PatientAccessRequest>(
    `/patients/${patientId}/access-requests/${requestId}/review`,
    {
      method: "POST",
      body: JSON.stringify({ decision }),
    },
  );
}

export function listPatientCaregivers(patientId: string): Promise<CaregiverRelationship[]> {
  return apiFetch<CaregiverRelationship[]>(`/patients/${patientId}/caregivers`, {
    method: "GET",
  });
}

export function assignCaregiver(
  patientId: string,
  payload: AssignCaregiverPayload,
): Promise<CaregiverRelationship> {
  return apiFetch<CaregiverRelationship>(`/patients/${patientId}/caregivers`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function updateCaregiverRelationship(
  patientId: string,
  relationshipId: string,
  payload: UpdateCaregiverPayload,
): Promise<CaregiverRelationship> {
  return apiFetch<CaregiverRelationship>(`/patients/${patientId}/caregivers/${relationshipId}`, {
    method: "PATCH",
    body: JSON.stringify(payload),
  });
}

export function listPatientConsents(patientId: string): Promise<ConsentRecord[]> {
  return apiFetch<ConsentRecord[]>(`/patients/${patientId}/consents`, { method: "GET" });
}

export function updatePatientConsent(
  patientId: string,
  scope: string,
  status: ConsentStatus,
  notes?: string,
): Promise<ConsentRecord> {
  return apiFetch<ConsentRecord>(`/patients/${patientId}/consents/${scope}`, {
    method: "PUT",
    body: JSON.stringify({ status, notes }),
  });
}

export function listPatientAuditLogs(patientId: string, limit = 25): Promise<AuditLogEntry[]> {
  return apiFetch<AuditLogEntry[]>(`/patients/${patientId}/audit-logs?limit=${limit}`, {
    method: "GET",
  });
}

export function listFamilyMembers(patientId: string): Promise<FamilyMember[]> {
  return apiFetch<FamilyMember[]>(`/patients/${patientId}/family-members`, {
    method: "GET",
  });
}

export function createFamilyMember(
  patientId: string,
  payload: { full_name: string; relationship_to_patient: string; bio?: string; birth_year?: number },
): Promise<FamilyMember> {
  return apiFetch<FamilyMember>(`/patients/${patientId}/family-members`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function linkPatientUser(
  patientId: string,
  patientUserEmail: string,
): Promise<Patient> {
  return apiFetch<Patient>(`/patients/${patientId}/link-user`, {
    method: "POST",
    body: JSON.stringify({ patient_user_email: patientUserEmail }),
  });
}
