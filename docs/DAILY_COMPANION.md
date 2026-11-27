# Masthishq Daily Life Companion

## 1. Data Model Reuse & Extensions

Implemented in `backend/app/models/companion.py` and migrated in `backend/alembic/versions/20261127_0004_phase5_daily_companion.py`:
- **`Reminder` / `Routine` (`reminders`):** Reuses the existing `Reminder` table (`Routine` aliases `Reminder`) extended with `timezone`, `is_paused`, `grace_period_minutes`, `start_date`, and `end_date`. Supports `routine`, `meal`, `hydration`, `activity`, `medication`, `appointment`, and `family_visit`.
- **`Schedule` (`companion_schedules`):** Stores `once`, `daily`, `weekdays`, and `weekly` schedules in the configured IANA timezone (`zoneinfo.ZoneInfo`) and computes UTC `next_run_at`.
- **`MedicationReminder`, `Appointment`, `FamilyVisit`:** Normalized detail extensions linked 1:1 to `Reminder`.
- **`Acknowledgement` (`acknowledgements`):** Tracks each scheduled occurrence (`due`, `snoozed`, `acknowledged`, `missed`) with snooze count and timestamps.
- **`CaregiverNotification` (`caregiver_notifications`):** Tracks alerts dispatched via `NotificationDeliveryPort` (`InAppNotificationDelivery`).

---

## 2. Medication & Acknowledgement Safety Rules

1. **Caregiver-Entered Medication Only:** Medication reminders require an explicit `medication_detail` (`medication_name` + `caregiver_instructions`) authored by an authorized caregiver or administrator. Masthishq never prescribes medications, infers dosages, or generates medical instructions.
2. **Non-Proof Acknowledgement:** Every occurrence response includes `acknowledgement_disclaimer` clarifying that acknowledging a reminder records only that it was viewed, not proof that an activity or medication was completed.
3. **Patient Isolation:** All companion endpoints enforce `AuthorizationService.resolve_patient_access()` on `patient_id`.
