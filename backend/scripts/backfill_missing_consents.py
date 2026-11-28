"""
One-time backfill: add voice_playback, face_recognition, and object_recognition consent
records (status=granted) for any patient that is missing them.

Usage:
    uv run python scripts/backfill_missing_consents.py
"""

from __future__ import annotations

import sys
import os

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from datetime import UTC, datetime

from sqlalchemy import create_engine, select, text
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models import Patient, ConsentRecord
from app.models.enums import ConsentScope, ConsentStatus

MISSING_SCOPES = [
    # voice_playback was absent from the original default seed; backfill for existing patients.
    # face_recognition and object_recognition are opt-in by design — do NOT backfill them.
    ConsentScope.VOICE_PLAYBACK,
]


def backfill(db: Session) -> None:
    patients = list(db.scalars(select(Patient)).all())
    print(f"Found {len(patients)} patient(s).")
    now = datetime.now(UTC)

    # Find a fallback grantor (any user) for patients without a linked user_id
    fallback_user_id = db.scalar(text("SELECT id FROM users LIMIT 1"))

    for patient in patients:
        grantor_id = patient.user_id or fallback_user_id
        if grantor_id is None:
            print(f"  ! {patient.display_name} ({patient.id}): no user in DB, skipping")
            continue

        with db.no_autoflush:
            existing_scopes = set(
                db.scalars(
                    select(ConsentRecord.scope).where(ConsentRecord.patient_id == patient.id)
                ).all()
            )
        for scope in MISSING_SCOPES:
            if scope.value not in existing_scopes:
                db.add(
                    ConsentRecord(
                        patient_id=patient.id,
                        scope=scope.value,
                        status=ConsentStatus.GRANTED.value,
                        granted_by_user_id=grantor_id,
                        granted_at=now,
                        notes="Backfilled by backfill_missing_consents.py",
                    )
                )
                print(f"  + {patient.display_name} ({patient.id}): added {scope.value}")
            else:
                print(f"  ✓ {patient.display_name} ({patient.id}): {scope.value} already present")

    db.commit()
    print("Done.")


if __name__ == "__main__":
    settings = get_settings()
    engine = create_engine(str(settings.database_url))
    with Session(engine) as session:
        backfill(session)
