"""Tests for SQLAlchemy database models, relationships, UUIDs, and DB initialization."""

from datetime import date, time
from uuid import UUID

from fastapi import FastAPI
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.security import hash_password
from app.models import (
    AuditLog,
    Caregiver,
    CaregiverPatientRelationship,
    ConsentRecord,
    FamilyMember,
    Memory,
    MemoryCategory,
    MemoryImage,
    Patient,
    Reminder,
    User,
    VoiceRecording,
)
from app.models.enums import ConsentScope, ConsentStatus, PermissionLevel, ReminderType, UserRole
from app.repositories.init_db import DEFAULT_MEMORY_CATEGORIES, seed_memory_categories


def test_default_memory_categories_seeded_idempotently(
    app_instance: FastAPI,
    db_session: Session,
) -> None:
    categories = db_session.scalars(select(MemoryCategory)).all()
    slugs = {cat.slug for cat in categories}
    expected = {item[0] for item in DEFAULT_MEMORY_CATEGORIES}
    assert expected.issubset(slugs)

    # Re-running seed must be idempotent
    second_pass = seed_memory_categories(db_session)
    assert len(second_pass) == len(categories)


def test_core_entities_relationships_and_uuid_keys(
    app_instance: FastAPI,
    db_session: Session,
) -> None:
    caregiver_user = User(
        email="family.lead@example.com",
        password_hash=hash_password("StrongPass123!"),
        full_name="Meera Rao",
        role=UserRole.CAREGIVER.value,
    )
    db_session.add(caregiver_user)
    db_session.flush()

    caregiver = Caregiver(user_id=caregiver_user.id, relationship_title="Daughter")
    patient = Patient(
        created_by_user_id=caregiver_user.id,
        display_name="Raghavendra Rao",
        preferred_name="Appa",
        date_of_birth=date(1948, 5, 12),
    )
    db_session.add_all([caregiver, patient])
    db_session.flush()

    assert isinstance(caregiver_user.id, UUID)
    assert isinstance(patient.id, UUID)

    relationship = CaregiverPatientRelationship(
        caregiver_id=caregiver.id,
        patient_id=patient.id,
        relationship_label="Daughter",
        permission_level=PermissionLevel.PRIMARY.value,
        can_manage_memories=True,
        can_manage_consents=True,
    )
    family_member = FamilyMember(
        patient_id=patient.id,
        created_by_user_id=caregiver_user.id,
        full_name="Ananya Rao",
        relationship_to_patient="Granddaughter",
        birth_year=2012,
    )
    category = db_session.scalar(select(MemoryCategory).where(MemoryCategory.slug == "family"))
    assert category is not None

    memory = Memory(
        patient_id=patient.id,
        contributor_id=caregiver_user.id,
        category_id=category.id,
        title="Ananya's Piano Recital",
        description="A warm evening watching Ananya play classical melodies.",
        event_date=date(2023, 8, 19),
        related_people_names=["Ananya Rao"],
    )
    memory.related_family_members.append(family_member)

    consent = ConsentRecord(
        patient_id=patient.id,
        scope=ConsentScope.MEMORY_STORAGE.value,
        status=ConsentStatus.GRANTED.value,
        granted_by_user_id=caregiver_user.id,
    )
    reminder = Reminder(
        patient_id=patient.id,
        created_by_user_id=caregiver_user.id,
        title="Morning walk",
        reminder_type=ReminderType.ROUTINE.value,
        scheduled_time=time(7, 30),
    )
    voice = VoiceRecording(
        patient_id=patient.id,
        recorded_by_user_id=caregiver_user.id,
        title="Good morning Dad",
        storage_key=f"patients/{patient.id}/voice/sample.mp3",
        mime_type="audio/mpeg",
        duration_seconds=18,
    )
    audit = AuditLog(
        patient_id=patient.id,
        actor_user_id=caregiver_user.id,
        action="test.seed",
        resource_type="patient",
        resource_id=str(patient.id),
    )

    db_session.add_all([relationship, family_member, memory, consent, reminder, voice, audit])
    db_session.flush()

    image = MemoryImage(
        memory_id=memory.id,
        patient_id=patient.id,
        uploaded_by_user_id=caregiver_user.id,
        storage_key=f"patients/{patient.id}/memories/{memory.id}/photo.jpg",
        original_filename="photo.jpg",
        mime_type="image/jpeg",
        file_size_bytes=2048,
        checksum_sha256="a" * 64,
    )
    db_session.add(image)
    db_session.commit()
    db_session.refresh(patient)

    assert len(patient.caregiver_relationships) == 1
    assert len(patient.memories) == 1
    assert patient.memories[0].images[0].original_filename == "photo.jpg"
    assert patient.memories[0].related_family_members[0].full_name == "Ananya Rao"
    assert len(patient.reminders) == 1
    assert len(patient.voice_recordings) == 1
