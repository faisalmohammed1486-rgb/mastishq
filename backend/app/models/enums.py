"""Domain enumerations shared across ORM models and validation schemas."""

from enum import StrEnum


class UserRole(StrEnum):
    """System-wide user roles."""

    PATIENT = "patient"
    CAREGIVER = "caregiver"
    ADMINISTRATOR = "administrator"


class PermissionLevel(StrEnum):
    """Caregiver permission tiers for a specific patient."""

    PRIMARY = "primary"
    CONTRIBUTOR = "contributor"
    VIEWER = "viewer"


class RelationshipStatus(StrEnum):
    """Lifecycle status of a caregiver-patient relationship."""

    PENDING = "pending"
    ACTIVE = "active"
    REVOKED = "revoked"


class InvitationStatus(StrEnum):
    """Lifecycle status of a caregiver invitation."""

    PENDING = "pending"
    ACCEPTED = "accepted"
    REJECTED = "rejected"
    EXPIRED = "expired"
    REVOKED = "revoked"


class PatientAccessRequestStatus(StrEnum):
    """Lifecycle state for requests to join a patient's caregiver network."""

    PENDING = "pending"
    APPROVED = "approved"
    REJECTED = "rejected"


class ContributionStage(StrEnum):
    """Multi-caregiver memory contribution and approval workflow stages."""

    DRAFT = "draft"
    SUBMITTED = "submitted"
    PENDING_REVIEW = "pending_review"
    APPROVED = "approved"
    REJECTED = "rejected"


class VerificationStatus(StrEnum):
    """Caregiver review status for submitted memories."""

    PENDING = "pending"
    VERIFIED = "verified"
    REJECTED = "rejected"


class ConsentStatus(StrEnum):
    """Consent state for patient data and memory usage."""

    PENDING = "pending"
    GRANTED = "granted"
    REVOKED = "revoked"


class ConsentScope(StrEnum):
    """Explicit consent scopes governing patient data processing."""

    MEMORY_STORAGE = "memory_storage"
    SEMANTIC_INDEXING = "semantic_indexing"
    MEDIA_STORAGE = "media_storage"
    CAREGIVER_SHARING = "caregiver_sharing"
    AI_STORYTELLING = "ai_storytelling"
    VOICE_PLAYBACK = "voice_playback"
    FACE_RECOGNITION = "face_recognition"
    OBJECT_RECOGNITION = "object_recognition"


class SyncStatus(StrEnum):
    """Synchronization state between PostgreSQL and Qdrant."""

    PENDING = "pending"
    SYNCED = "synced"
    FAILED = "failed"
    DELETED = "deleted"


class ReminderType(StrEnum):
    """Categories for daily companion reminders."""

    ROUTINE = "routine"
    MEAL = "meal"
    HYDRATION = "hydration"
    ACTIVITY = "activity"
    MEDICATION = "medication"
    APPOINTMENT = "appointment"
    FAMILY_VISIT = "family_visit"


class RecurrenceFrequency(StrEnum):
    """Supported recurrence patterns for companion schedules."""

    ONCE = "once"
    DAILY = "daily"
    WEEKDAYS = "weekdays"
    WEEKLY = "weekly"


class OccurrenceStatus(StrEnum):
    """Lifecycle state of a scheduled reminder occurrence."""

    DUE = "due"
    SNOOZED = "snoozed"
    ACKNOWLEDGED = "acknowledged"
    MISSED = "missed"


class NotificationStatus(StrEnum):
    """Delivery state for caregiver notifications."""

    PENDING = "pending"
    SENT = "sent"
    READ = "read"
