# Caregiver Contribution Network

**Phase 07 — Masthishq**

The Caregiver Contribution Network allows an extended family of authorized caregivers to collaboratively build a patient's memory library. Caregivers may save drafts or share memories directly; memory and photo approvals are not required.

---

## Overview

```
Invitation sent → Invitation accepted → Contribution created (Draft)
                                           ↓
                                       Submitted
                                           ↓
                                    Pending Review
                                           ↓
                              Approved ───────── Rejected
                                 ↓
                        Qdrant indexed → AI retrieval
```

---

## Invitation Flow

A primary caregiver (or administrator) invites a family member or secondary caregiver by email.

### Endpoints

| Method | Path | Description |
|--------|------|-------------|
| `POST` | `/api/v1/patients/{patient_id}/invitations` | Send an invitation |
| `GET` | `/api/v1/patients/{patient_id}/invitations` | List patient invitations |
| `DELETE` | `/api/v1/patients/{patient_id}/invitations/{id}` | Revoke a pending invitation |
| `GET` | `/api/v1/invitations/mine` | List invitations addressed to the signed-in user |
| `POST` | `/api/v1/invitations/{id}/accept` | Accept by invitation ID |
| `POST` | `/api/v1/invitations/{id}/reject` | Reject by invitation ID |
| `POST` | `/api/v1/invitations/accept-by-token` | Accept via one-time email token |

### Rules

- A caregiver may not invite themselves.
- Invitations expire after 7 days; expired invitations return `410 Gone` on accept.
- Only caregivers and administrators may accept invitations (patient-role accounts are blocked).
- Once accepted, the system creates a `CaregiverPatientRelationship` with the configured permission level.
- The inviter's identity and timestamp are recorded in the audit log.

## Family Access by Patient Code

Each patient profile has a permanent share code. A registered caregiver can enter that code from the patient-selection screen to request access. The code identifies the patient; it is **not** an API key or a credential and does not grant access by itself.

The patient or a primary caregiver reviews the access request in the profile. Approval links the requester as a contributor, who can share memories but cannot manage consent. Rejected requests do not grant access; the caregiver can submit a new request later.

The profile displays the code and the outstanding access requests. Contributors can use the existing memory workflow, including photo and voice-message uploads. Video uploads are not currently supported.

### Endpoints

| Method | Path | Description |
|--------|------|-------------|
| `GET` | `/api/v1/patients/{patient_id}/sharing` | View the patient code and incoming requests (patient or primary caregiver) |
| `POST` | `/api/v1/patients/access-requests` | Request access using a patient code |
| `GET` | `/api/v1/patients/access-requests/mine` | List the signed-in caregiver's access requests |
| `POST` | `/api/v1/patients/{patient_id}/access-requests/{request_id}/review` | Approve or reject a request |

### Permission Levels

| Level | Can contribute | Can approve access requests | Can manage invitations |
|-------|---------------|-------------|------------------------|
| `viewer` | No | No | No |
| `contributor` | Yes | No | No |
| `primary` | Yes | Yes | Yes |
| `administrator` | Yes | Yes | Yes |

---

## Contribution Sharing

Caregivers can save a private draft or share a contribution immediately. Sharing makes
the memory available to the patient and AI features when the patient has granted the
required memory-storage consent. No caregiver review or memory/photo approval step is
required. Existing draft and rejected records remain private until a caregiver shares
them; existing consented submissions are published by the database migration.

### Endpoints

| Method | Path | Description |
|--------|------|-------------|
| `POST` | `/api/v1/patients/{patient_id}/contributions` | Create a private draft or share immediately (`submit_immediately`) |
| `PATCH` | `/api/v1/patients/{patient_id}/contributions/{id}` | Update a private draft |
| `POST` | `/api/v1/patients/{patient_id}/contributions/{id}/submit` | Share a draft directly with the patient |
| `GET` | `/api/v1/patients/{patient_id}/contributions` | List contributions |

---

## Patient Visibility and AI Retrieval

Patient-facing retrieval requires granted memory-storage consent and excludes private
drafts and rejected records:

1. **`retrieval_service.search()`** — Patient results are restricted to shared memories.
2. **`narration_service.narrate_memory()`** — Narration is available for shared memories.
3. **`memory_service._sync_single_memory()`** — Shared memories are indexed into Qdrant.

Caregivers may view private drafts in their workspace. Caregiver-access requests still
require patient approval, and biometric recognition continues to require patient-level
and per-person consent.

---

## Voice Messages

Authorized caregivers can upload a voice message (`.wav`, `.mp3`, `.ogg`, `.webm`) optionally linked to an existing memory.

| Method | Path | Description |
|--------|------|-------------|
| `POST` | `/api/v1/patients/{patient_id}/voice-messages` | Upload a voice message |
| `GET` | `/api/v1/patients/{patient_id}/voice-messages` | List voice messages |
| `GET` | `/api/v1/patients/{patient_id}/voice-messages/{id}/audio` | Stream audio (authorized only) |

Voice messages are stored as `VoiceRecording` records with an optional `memory_id` foreign key. Audio is stored in the local object store and is not accessible without a valid caregiver session.

---

## Caregiver Dashboard

The dashboard aggregates everything a primary caregiver needs to manage the contribution network.

**Endpoint:** `GET /api/v1/patients/{patient_id}/caregiver-dashboard`

**Response includes:**

- `caregivers` — Directory of active caregivers and their permission levels.
- `pending_invitations` — Invitations awaiting acceptance.
- `draft_submissions` — Private drafts.
- `approved_submissions` — Memories shared with the patient.
- `pending_submissions` and `rejected_submissions` — Legacy workflow records, not a review queue.
- `audit_log` — Recent audit entries for the patient.

Only caregivers with an active relationship to the patient can access the dashboard. Patient-role accounts and unrelated caregivers receive HTTP 403.

---

## Audit Trail

Every significant action records an entry in `AuditLog`:

| Action | Recorded fields |
|--------|-----------------|
| Invitation sent | invitee email, permission level, inviter ID |
| Invitation accepted / rejected | invitation ID, responding user ID |
| Invitation revoked | invitation ID, actor ID |
| Caregiver access revoked | caregiver ID, permission history |
| Contribution submitted | contribution ID, submitter ID |
| Access request reviewed | decision, actor ID |
| Voice message uploaded | file metadata, uploader ID |

---

## Data Models

### `CaregiverInvitation`

| Column | Type | Notes |
|--------|------|-------|
| `id` | UUID PK | |
| `patient_id` | UUID FK | Patient the invitation is for |
| `invited_by_user_id` | UUID FK | Sending caregiver |
| `invitee_email` | String | Recipient email |
| `invitee_name` | String | Recipient display name |
| `relationship_label` | String | e.g. "daughter" |
| `permission_level` | String | primary / contributor / viewer |
| `token` | String | One-time URL-safe token for email links |
| `status` | Enum | pending / accepted / rejected / revoked / expired |
| `expires_at` | Timestamp | Auto-set to 7 days after creation |
| `accepted_by_user_id` | UUID FK nullable | Set on acceptance |

### Extended `Memory` fields (Phase 07 additions)

| Column | Type | Notes |
|--------|------|-------|
| `workflow_stage` | Enum | New records use draft or approved; older workflow values remain for migration compatibility |
| `submitted_by_user_id` | UUID FK nullable | Contributor who submitted |
| `submitted_at` | Timestamp nullable | Submission time |
| `reviewed_by_user_id` | UUID FK nullable | Legacy review metadata |
| `reviewed_at` | Timestamp nullable | Legacy review metadata |
| `review_notes` | Text nullable | Legacy review metadata |
| `rejection_reason` | Text nullable | Legacy review metadata |

### Extended `VoiceRecording` fields (Phase 07 additions)

| Column | Type | Notes |
|--------|------|-------|
| `memory_id` | UUID FK nullable | Linked memory |
| `original_filename` | String nullable | Uploaded filename |
| `file_size_bytes` | Integer nullable | File size in bytes |

---

## Migration

Phase 07 migration file: `alembic/versions/20261127_0006_phase7_caregiver_contributions.py`

Creates:
- `caregiver_invitations` table
- `workflow_stage`, `submitted_by_user_id`, `submitted_at`, `reviewed_by_user_id`, `reviewed_at`, `review_notes`, `rejection_reason` columns on `memories`
- `memory_id`, `original_filename`, `file_size_bytes` columns on `voice_recordings`

---

## Safety and Consent

- Patient isolation is enforced at every endpoint via `AuthorizationService.resolve_patient_access()`.
- Shared contributions require patient memory-storage consent before entering AI retrieval.
- Voice message audio is served only to users with an active caregiver relationship.
- Invitation tokens are single-use and expire after 7 days.
- No contribution — shared or otherwise — ever overrides verified medical information or clinical records.
