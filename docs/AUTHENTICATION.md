# Masthishq Authentication & Authorization

## 1. Overview

Masthishq uses stateless **JWT Access Tokens** paired with **persisted, revocable Refresh Tokens** and **bcrypt** password hashing (`rounds=12`).

- **Password Hashing:** `backend/app/core/security.py` (`hash_password`, `verify_password`) using `bcrypt`. Passwords are never logged or returned in API schemas.
- **Access Tokens:** Short-lived (`ACCESS_TOKEN_EXPIRE_MINUTES`, default 30m) HS256 JWTs carrying `sub` (User UUID), `role`, `type="access"`, `jti`, `iat`, and `exp`.
- **Refresh Tokens:** Longer-lived (`REFRESH_TOKEN_EXPIRE_DAYS`, default 7d) HS256 JWTs tracked in PostgreSQL (`refresh_tokens` table) by `token_jti`.
  - **Rotation:** `POST /api/v1/auth/refresh` revokes the presented `token_jti` and issues a fresh access + refresh token pair. Reusing a rotated token fails with `401`.
  - **Logout:** `POST /api/v1/auth/logout` marks the user's refresh token `revoked_at` timestamp in PostgreSQL.

---

## 2. Endpoints

| Method | Path | Auth | Purpose |
| :--- | :--- | :--- | :--- |
| `POST` | `/api/v1/auth/register` | Public | Register `caregiver` or `patient` (`administrator` disabled by default unless `ALLOW_ADMIN_REGISTRATION=true`) |
| `POST` | `/api/v1/auth/login` | Public | Verify email/password and return access + refresh tokens |
| `POST` | `/api/v1/auth/refresh` | Public | Rotate active refresh token and issue a new pair |
| `POST` | `/api/v1/auth/logout` | Bearer | Revoke refresh token |
| `GET` | `/api/v1/auth/me` | Bearer | Return current user and caregiver profile metadata |
| `PATCH` | `/api/v1/auth/me` | Bearer | Update current user's name and caregiver details |

---

## 3. Roles & Patient-Level Access Restrictions

1. **`patient`**:
   - Automatically receives a linked `Patient` profile (`patients.user_id`) and default `ConsentRecord` entries upon registration.
   - Can only view their own `Patient` record, verified & consented memories, and manage their own consents. Cannot create other patient profiles or view unverified/other-patient data.
2. **`caregiver`**:
   - Automatically receives a `Caregiver` profile (`caregivers.user_id`).
   - Creating a patient (`POST /api/v1/patients`) assigns a `primary` `CaregiverPatientRelationship` (`can_manage_memories=True`, `can_manage_consents=True`, `status="active"`).
   - Access to any patient is enforced by `AuthorizationService.resolve_patient_access()` checking an `active` `CaregiverPatientRelationship` for `(caregiver_id, patient_id)` and permission tier (`primary`, `contributor`, `viewer`).
3. **`administrator`**:
   - System-wide administrative access, subject to immutable `AuditLog` recording.

All denied cross-patient access attempts return `403 Forbidden` and write a `"denied"` entry to `audit_logs`.
