import type { CaregiverRelationship, Patient, User } from "../types/api";

export function canManagePatientConsents(
  user: User | null,
  patient: Patient | null,
  caregivers: CaregiverRelationship[],
): boolean {
  if (!user || !patient) return false;
  if (user.role === "administrator") return true;
  if (user.role === "patient") return patient.user_id === user.id;

  const relationship = caregivers.find(
    (caregiver) => caregiver.caregiver_user_id === user.id && caregiver.status === "active",
  );
  return (
    relationship?.permission_level === "primary" ||
    relationship?.can_manage_consents === true
  );
}

export function canManagePatientCaregivers(
  user: User | null,
  caregivers: CaregiverRelationship[],
): boolean {
  if (!user) return false;
  if (user.role === "administrator") return true;

  return caregivers.some(
    (caregiver) =>
      caregiver.caregiver_user_id === user.id &&
      caregiver.status === "active" &&
      caregiver.permission_level === "primary",
  );
}
