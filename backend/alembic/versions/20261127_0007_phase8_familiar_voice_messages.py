"""Phase 08 — Familiar Voice Messages management columns on voice_recordings.

Revision ID: 20261127_0007
Revises: 20261127_0006_phase7_caregiver_contributions
Create Date: 2026-11-27
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "20261127_0007"
down_revision = "20261127_0006_phase7_caregiver_contributions"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("voice_recordings", schema=None) as batch_op:
        batch_op.add_column(
            sa.Column(
                "family_member_id",
                sa.Uuid(),
                sa.ForeignKey("family_members.id", ondelete="SET NULL"),
                nullable=True,
            )
        )
        batch_op.add_column(
            sa.Column("is_available", sa.Boolean(), nullable=False, server_default="1")
        )
        batch_op.add_column(
            sa.Column(
                "scheduled_playback_at",
                sa.DateTime(timezone=True),
                nullable=True,
            )
        )
        batch_op.add_column(sa.Column("description", sa.Text(), nullable=True))
        batch_op.add_column(
            sa.Column(
                "consent_acknowledged",
                sa.Boolean(),
                nullable=False,
                server_default="0",
            )
        )
        batch_op.add_column(
            sa.Column("consent_revoked_at", sa.DateTime(timezone=True), nullable=True)
        )
        batch_op.add_column(
            sa.Column(
                "consent_revoked_by_user_id",
                sa.Uuid(),
                sa.ForeignKey("users.id", ondelete="SET NULL"),
                nullable=True,
            )
        )
        batch_op.create_index(
            "ix_voice_recordings_family_member_id", ["family_member_id"]
        )
        batch_op.create_index("ix_voice_recordings_is_available", ["is_available"])


def downgrade() -> None:
    with op.batch_alter_table("voice_recordings", schema=None) as batch_op:
        batch_op.drop_index("ix_voice_recordings_is_available")
        batch_op.drop_index("ix_voice_recordings_family_member_id")
        batch_op.drop_column("consent_revoked_by_user_id")
        batch_op.drop_column("consent_revoked_at")
        batch_op.drop_column("consent_acknowledged")
        batch_op.drop_column("description")
        batch_op.drop_column("scheduled_playback_at")
        batch_op.drop_column("is_available")
        batch_op.drop_column("family_member_id")
