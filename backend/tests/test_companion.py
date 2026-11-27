"""Tests for Phase 05 Daily Life Companion scheduling, timezones, snoozing, and safety."""

from datetime import UTC, date, datetime, time, timedelta

from fastapi.testclient import TestClient

from app.services.companion_service import compute_next_run_at


def _setup_patient(client: TestClient, email: str, name: str) -> tuple[dict[str, str], str]:
    reg = client.post(
        "/api/v1/auth/register",
        json={
            "email": email,
            "password": "Password123!",
            "full_name": "Caregiver",
            "role": "caregiver",
        },
    )
    assert reg.status_code == 201
    headers = {"Authorization": f"Bearer {reg.json()['tokens']['access_token']}"}
    patient = client.post(
        "/api/v1/patients",
        headers=headers,
        json={"display_name": name},
    )
    assert patient.status_code == 201
    return headers, patient.json()["id"]


def test_timezone_and_recurrence_calculations() -> None:
    # 09:00 Asia/Kolkata (UTC+05:30) == 03:30 UTC
    ref = datetime(2026, 11, 27, 2, 0, tzinfo=UTC)  # 07:30 IST on Friday
    daily_ist = compute_next_run_at(
        frequency="daily",
        time_of_day=time(9, 0),
        days_of_week=[],
        specific_date=None,
        timezone_name="Asia/Kolkata",
        after_utc=ref,
    )
    assert daily_ist == datetime(2026, 11, 27, 3, 30, tzinfo=UTC)

    # Weekdays schedule starting Saturday 2026-11-28 skips weekend -> Monday 2026-11-30
    sat_utc = datetime(2026, 11, 28, 8, 0, tzinfo=UTC)
    weekday_next = compute_next_run_at(
        frequency="weekdays",
        time_of_day=time(8, 30),
        days_of_week=[],
        specific_date=None,
        timezone_name="UTC",
        after_utc=sat_utc,
    )
    assert weekday_next == datetime(2026, 11, 30, 8, 30, tzinfo=UTC)

    # Weekly schedule targeting Wednesdays (weekday=2)
    weekly_wed = compute_next_run_at(
        frequency="weekly",
        time_of_day=time(10, 0),
        days_of_week=[2],
        specific_date=None,
        timezone_name="UTC",
        after_utc=sat_utc,
    )
    assert weekly_wed == datetime(2026, 12, 2, 10, 0, tzinfo=UTC)

    # Once schedule
    once_run = compute_next_run_at(
        frequency="once",
        time_of_day=time(15, 0),
        days_of_week=[],
        specific_date=date(2026, 12, 1),
        timezone_name="UTC",
        after_utc=sat_utc,
    )
    assert once_run == datetime(2026, 12, 1, 15, 0, tzinfo=UTC)


def test_reminder_lifecycle_snooze_ack_missed_and_medication_safety(client: TestClient) -> None:
    headers, patient_id = _setup_patient(client, "comp.owner@example.com", "Raghavendra Rao")

    # Invalid timezone rejected (422)
    bad_tz = client.post(
        f"/api/v1/patients/{patient_id}/companion/reminders",
        headers=headers,
        json={
            "title": "Water Break",
            "reminder_type": "hydration",
            "timezone": "Mars/Olympus",
            "schedule": {"frequency": "daily", "time_of_day": "09:00:00", "days_of_week": []},
        },
    )
    assert bad_tz.status_code == 422

    # Medication reminder without explicit caregiver_instructions rejected (422)
    bad_med = client.post(
        f"/api/v1/patients/{patient_id}/companion/reminders",
        headers=headers,
        json={
            "title": "Morning Tablet",
            "reminder_type": "medication",
            "timezone": "UTC",
            "schedule": {"frequency": "daily", "time_of_day": "08:00:00", "days_of_week": []},
        },
    )
    assert bad_med.status_code == 422

    # Valid caregiver-authored medication reminder
    med_resp = client.post(
        f"/api/v1/patients/{patient_id}/companion/reminders",
        headers=headers,
        json={
            "title": "Morning Blood Pressure Pill",
            "reminder_type": "medication",
            "timezone": "UTC",
            "grace_period_minutes": 30,
            "schedule": {"frequency": "daily", "time_of_day": "08:00:00", "days_of_week": []},
            "medication_detail": {
                "medication_name": "Caregiver Listed Tablet",
                "caregiver_dosage_note": "1 tablet as written on box",
                "caregiver_instructions": "Take with breakfast after morning walk.",
            },
        },
    )
    assert med_resp.status_code == 201
    med_id = med_resp.json()["id"]
    next_run_iso = med_resp.json()["schedules"][0]["next_run_at"]
    next_run = datetime.fromisoformat(next_run_iso.replace("Z", "+00:00"))

    # Trigger processing right at scheduled time -> creates DUE occurrence
    proc_due = client.post(
        f"/api/v1/patients/{patient_id}/companion/process",
        headers=headers,
        params={"as_of": (next_run + timedelta(minutes=1)).isoformat()},
    )
    assert proc_due.status_code == 200
    assert proc_due.json()["due_created_count"] == 1

    # Dashboard shows current reminder
    dash = client.get(
        f"/api/v1/patients/{patient_id}/companion/dashboard",
        headers=headers,
    )
    assert dash.status_code == 200
    current = dash.json()["current_reminder"]
    assert current is not None
    occ_id = current["id"]
    assert current["medication_detail"]["caregiver_instructions"] == (
        "Take with breakfast after morning walk."
    )

    # Snooze occurrence
    snoozed = client.post(
        f"/api/v1/patients/{patient_id}/companion/occurrences/{occ_id}/snooze",
        headers=headers,
        json={"minutes": 15},
    )
    assert snoozed.status_code == 200
    assert snoozed.json()["status"] == "snoozed"
    assert snoozed.json()["snooze_count"] == 1

    # Acknowledge occurrence -> includes non-proof disclaimer
    acked = client.post(
        f"/api/v1/patients/{patient_id}/companion/occurrences/{occ_id}/acknowledge",
        headers=headers,
        json={"note": "Seen at kitchen table"},
    )
    assert acked.status_code == 200
    assert acked.json()["status"] == "acknowledged"
    assert "not proof" in acked.json()["acknowledgement_disclaimer"].lower()

    # Create a second routine and let it miss grace period -> caregiver notification created
    routine_resp = client.post(
        f"/api/v1/patients/{patient_id}/companion/reminders",
        headers=headers,
        json={
            "title": "Afternoon Tea",
            "reminder_type": "meal",
            "timezone": "UTC",
            "grace_period_minutes": 15,
            "schedule": {"frequency": "daily", "time_of_day": "16:00:00", "days_of_week": []},
        },
    )
    assert routine_resp.status_code == 201
    tea_next = datetime.fromisoformat(
        routine_resp.json()["schedules"][0]["next_run_at"].replace("Z", "+00:00")
    )

    client.post(
        f"/api/v1/patients/{patient_id}/companion/process",
        headers=headers,
        params={"as_of": (tea_next + timedelta(minutes=1)).isoformat()},
    )
    proc_missed = client.post(
        f"/api/v1/patients/{patient_id}/companion/process",
        headers=headers,
        params={"as_of": (tea_next + timedelta(minutes=25)).isoformat()},
    )
    assert proc_missed.status_code == 200
    assert proc_missed.json()["missed_marked_count"] >= 1
    assert proc_missed.json()["notifications_sent_count"] >= 1

    notifs = client.get(
        f"/api/v1/patients/{patient_id}/companion/notifications",
        headers=headers,
    )
    assert notifs.status_code == 200
    assert len(notifs.json()) >= 1
    notif_id = notifs.json()[0]["id"]

    read_resp = client.post(
        f"/api/v1/patients/{patient_id}/companion/notifications/{notif_id}/read",
        headers=headers,
    )
    assert read_resp.status_code == 200
    assert read_resp.json()["delivery_status"] == "read"

    # Pause medication reminder
    paused = client.patch(
        f"/api/v1/patients/{patient_id}/companion/reminders/{med_id}",
        headers=headers,
        json={"is_paused": True},
    )
    assert paused.status_code == 200
    assert paused.json()["is_paused"] is True


def test_companion_patient_isolation(client: TestClient) -> None:
    headers_a, patient_a = _setup_patient(client, "comp.iso.a@example.com", "Patient A")
    headers_b, _patient_b = _setup_patient(client, "comp.iso.b@example.com", "Patient B")

    client.post(
        f"/api/v1/patients/{patient_a}/companion/reminders",
        headers=headers_a,
        json={
            "title": "Evening Walk",
            "reminder_type": "activity",
            "timezone": "UTC",
            "schedule": {"frequency": "daily", "time_of_day": "18:00:00", "days_of_week": []},
        },
    )

    cross_dash = client.get(
        f"/api/v1/patients/{patient_a}/companion/dashboard",
        headers=headers_b,
    )
    assert cross_dash.status_code == 403

    cross_list = client.get(
        f"/api/v1/patients/{patient_a}/companion/reminders",
        headers=headers_b,
    )
    assert cross_list.status_code == 403
