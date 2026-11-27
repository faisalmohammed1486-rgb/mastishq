# Familiar Voice Messages

**Phase 08 — Masthishq**

The Familiar Voice Messages feature lets authorized family members and caregivers voluntarily record and share genuine voice messages with a patient. No voice cloning or synthetic audio is involved — only real recordings from real people.

---

## Overview

```
Caregiver records → Consent acknowledged → Uploaded → Available to patient
                                                            ↓
                                             Play / Pause / Resume / Repeat / Stop
                                                            ↓
                                       Caregiver can: update · toggle availability
                                                      revoke consent · delete
```

---

## Recording Flow

1. The contributor (caregiver or family member) navigates to **Record** in the app.
2. They grant microphone access in the browser.
3. They record, preview, pause, resume, and optionally re-record.
4. They add a title, optional description, and optionally link to a family member.
5. They check the consent acknowledgement box.
6. They upload the recording.

The browser records audio in `audio/webm` format using the MediaRecorder API.

---

## Storage

Audio files are stored in the local object store under the path:

```
patients/<patient_id>/voice/<recording_id>/<uuid>.<ext>
```

Supported formats: `audio/webm`, `audio/wav`, `audio/mpeg` (MP3), `audio/mp4` (M4A), `audio/ogg`.

Maximum upload size: 10 MB (inherits from the shared `LocalObjectStorage` limit).

Raw storage paths are **never** exposed through any API response. All audio access requires a valid caregiver session.

---

## Consent

Every upload requires explicit consent acknowledgement from the contributor. The consent statement clearly names the patient and states:

- The recording is voluntary.
- It will be stored securely.
- It may be played back for the named patient by authorised caregivers.
- Consent may be revoked at any time by any authorised caregiver.

Consent state is stored on `VoiceRecording.consent_status` as `granted` or `revoked`.

Revocation is **soft** — the audio file and metadata are retained with an audit trail until an explicit delete request is made.

---

## API Endpoints

| Method | Path | Description |
|--------|------|-------------|
| `POST` | `/api/v1/patients/{patient_id}/voice-messages` | Upload a new recording |
| `GET` | `/api/v1/patients/{patient_id}/voice-messages` | List recordings |
| `GET` | `/api/v1/patients/{patient_id}/voice-messages/{id}` | Get metadata |
| `GET` | `/api/v1/patients/{patient_id}/voice-messages/{id}/audio` | Stream audio (authorized) |
| `PATCH` | `/api/v1/patients/{patient_id}/voice-messages/{id}` | Update metadata |
| `POST` | `/api/v1/patients/{patient_id}/voice-messages/{id}/revoke-consent` | Revoke consent |
| `DELETE` | `/api/v1/patients/{patient_id}/voice-messages/{id}` | Delete permanently |

### Upload form fields

| Field | Required | Notes |
|-------|----------|-------|
| `audio` | Yes | Multipart file — WAV, WebM, MP3, OGG, M4A |
| `title` | Yes | 1–255 characters |
| `consent_acknowledged` | Yes | Must be `true` |
| `description` | No | Up to 2000 characters |
| `memory_id` | No | Link to an existing memory |
| `family_member_id` | No | Link to an enrolled family member |
| `scheduled_playback_at` | No | ISO 8601 datetime for scheduled playback |

---

## Management

Authorized caregivers can:

| Action | Endpoint |
|--------|----------|
| View all recordings (including unavailable) | `GET /voice-messages` |
| Update title, description, availability, links | `PATCH /voice-messages/{id}` |
| Schedule playback | `PATCH /voice-messages/{id}` with `scheduled_playback_at` |
| Toggle availability | `PATCH /voice-messages/{id}` with `is_available: false` |
| Revoke consent | `POST /voice-messages/{id}/revoke-consent` |
| Delete permanently | `DELETE /voice-messages/{id}` |

**Patients may not** update, revoke, or delete recordings. They are read-only consumers.

---

## Patient Audio Library

The **Listen** page (`AudioLibraryPage`) provides an accessible audio player designed for patients living with Alzheimer's disease or dementia:

- **Large playback controls** — play, pause, stop, repeat buttons with high contrast
- **Now-playing card** — displayed prominently in violet above the recording list
- **Volume slider** — adjustable, with mute toggle
- **Seek bar** — scrub through audio
- **Repeat toggle** — loop the current recording
- **Family member information** — name and relationship shown prominently
- **Recording description** — displayed in full below the now-playing card

Only `is_available = true` and `consent_status = granted` recordings are shown to patients. Revoked or hidden recordings are invisible from the patient interface.

---

## Privacy Enforcement

| Check | Where enforced |
|-------|---------------|
| Patient isolation | `AuthorizationService.resolve_patient_access()` on every endpoint |
| Audio access | Authorized endpoint only; no public URLs |
| Patient read-only | `is_patient_owner` check in service blocks update/delete/revoke |
| Consent gate | Patient list and audio stream check `consent_status == granted` and `is_available == true` |
| `Cache-Control: no-store` | Set on all audio stream responses |
| `X-Content-Type-Options: nosniff` | Set on all audio stream responses |

---

## Data Model (`VoiceRecording`)

Phase 08 added the following columns to the existing `voice_recordings` table:

| Column | Type | Notes |
|--------|------|-------|
| `family_member_id` | UUID FK nullable | Linked family member |
| `is_available` | Boolean | Whether visible to patients; default `true` |
| `scheduled_playback_at` | Timestamp nullable | Optional scheduled playback time |
| `description` | Text nullable | Contributor-supplied description |
| `consent_acknowledged` | Boolean | Explicit consent at upload; default `false` |
| `consent_revoked_at` | Timestamp nullable | Set when consent is revoked |
| `consent_revoked_by_user_id` | UUID FK nullable | Who revoked consent |

---

## Migration

Phase 08 migration file: `alembic/versions/20261127_0007_phase8_familiar_voice_messages.py`

Adds Phase 08 management columns to the `voice_recordings` table.

---

## Audit Trail

All significant actions are recorded in `AuditLog`:

| Action | Recorded |
|--------|---------|
| `voice_message.upload` | title, mime type |
| `voice_message.play` | title |
| `voice_message.update` | changed fields |
| `voice_message.consent_revoked` | title |
| `voice_message.delete` | title, storage key |

---

## Safety Notes

- This feature provides **genuine recordings only**. No text-to-speech, voice cloning, or synthetic imitation is used.
- Audio files are served exclusively through the authorized API; they are never publicly accessible.
- Consent may be revoked by any authorized caregiver at any time and takes effect immediately.
- The patient-facing library never displays recordings whose consent has been revoked or whose availability has been disabled.
