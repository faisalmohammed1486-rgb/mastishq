"""Publish existing submitted memories and remove verification gates.

Revision ID: 20261128_0010
Revises: 20261128_0009
Create Date: 2026-11-28
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "20261128_0010"
down_revision: str | Sequence[str] | None = "20261128_0009"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    connection = op.get_bind()
    connection.execute(
        sa.text(
            """
            UPDATE memories
            SET verification_status = 'verified',
                workflow_stage = 'approved'
            WHERE verification_status = 'pending'
              AND workflow_stage IN ('submitted', 'pending_review')
              AND consent_status = 'granted'
            """
        )
    )
    connection.execute(
        sa.text(
            """
            UPDATE family_members
            SET verification_status = 'verified'
            WHERE verification_status = 'pending'
            """
        )
    )


def downgrade() -> None:
    # Promotion is intentionally irreversible; inferring which records were changed
    # here could incorrectly unpublish memories created after this migration.
    pass
