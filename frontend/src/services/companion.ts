import { apiFetch } from "./apiClient";
import type {
  CaregiverNotification,
  CompanionDashboard,
  CompanionOccurrence,
  CompanionReminder,
  CompanionReminderType,
  RecurrenceFrequency,
} from "../types/api";

export interface CreateCompanionReminderPayload {
  title: string;
  instructions?: string;
  reminder_type: CompanionReminderType;
  timezone: string;
  grace_period_minutes?: number;
  schedule: {
    frequency: RecurrenceFrequency;
    time_of_day: string;
    days_of_week: number[];
    specific_date?: string;
  };
  medication_detail?: {
    medication_name: string;
    caregiver_dosage_note?: string;
    caregiver_instructions: string;
  };
  appointment_detail?: {
    provider_or_location: string;
    appointment_at: string;
    notes?: string;
  };
  family_visit_detail?: {
    visitor_name: string;
    relationship_label?: string;
    visit_at: string;
    notes?: string;
  };
}

export function fetchCompanionDashboard(patientId: string): Promise<CompanionDashboard> {
  return apiFetch<CompanionDashboard>(`/patients/${patientId}/companion/dashboard`, {
    method: "GET",
  });
}

export function listCompanionReminders(patientId: string): Promise<CompanionReminder[]> {
  return apiFetch<CompanionReminder[]>(`/patients/${patientId}/companion/reminders`, {
    method: "GET",
  });
}

export function createCompanionReminder(
  patientId: string,
  payload: CreateCompanionReminderPayload,
): Promise<CompanionReminder> {
  return apiFetch<CompanionReminder>(`/patients/${patientId}/companion/reminders`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function updateCompanionReminder(
  patientId: string,
  reminderId: string,
  payload: { is_paused?: boolean; is_active?: boolean; title?: string; instructions?: string },
): Promise<CompanionReminder> {
  return apiFetch<CompanionReminder>(`/patients/${patientId}/companion/reminders/${reminderId}`, {
    method: "PATCH",
    body: JSON.stringify(payload),
  });
}

export function deleteCompanionReminder(patientId: string, reminderId: string): Promise<void> {
  return apiFetch<void>(`/patients/${patientId}/companion/reminders/${reminderId}`, {
    method: "DELETE",
  });
}

export function processCompanionReminders(patientId: string): Promise<{
  due_created_count: number;
  missed_marked_count: number;
  notifications_sent_count: number;
}> {
  return apiFetch(`/patients/${patientId}/companion/process`, { method: "POST" });
}

export function snoozeCompanionOccurrence(
  patientId: string,
  occurrenceId: string,
  minutes = 15,
): Promise<CompanionOccurrence> {
  return apiFetch<CompanionOccurrence>(
    `/patients/${patientId}/companion/occurrences/${occurrenceId}/snooze`,
    {
      method: "POST",
      body: JSON.stringify({ minutes }),
    },
  );
}

export function acknowledgeCompanionOccurrence(
  patientId: string,
  occurrenceId: string,
  note?: string,
): Promise<CompanionOccurrence> {
  return apiFetch<CompanionOccurrence>(
    `/patients/${patientId}/companion/occurrences/${occurrenceId}/acknowledge`,
    {
      method: "POST",
      body: JSON.stringify({ note }),
    },
  );
}

export function listCompanionHistory(patientId: string): Promise<CompanionOccurrence[]> {
  return apiFetch<CompanionOccurrence[]>(`/patients/${patientId}/companion/history`, {
    method: "GET",
  });
}

export function listCompanionNotifications(patientId: string): Promise<CaregiverNotification[]> {
  return apiFetch<CaregiverNotification[]>(`/patients/${patientId}/companion/notifications`, {
    method: "GET",
  });
}

export function markCompanionNotificationRead(
  patientId: string,
  notificationId: string,
): Promise<CaregiverNotification> {
  return apiFetch<CaregiverNotification>(
    `/patients/${patientId}/companion/notifications/${notificationId}/read`,
    { method: "POST" },
  );
}
