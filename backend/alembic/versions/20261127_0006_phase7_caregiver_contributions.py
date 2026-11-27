"""Phase 7 Caregiver Contribution Network invitations, workflow, and voice links.

Revision ID: 20261127_0006
Revises: 20261127_0005
Create Date: 2026-11-27 18:32:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "20261127_0006"
down_revision: str | Sequence[str] | None = "20261127_0005"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "caregiver_invitations",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("patient_id", sa.Uuid(), nullable=False),
        sa.Column("invited_by_user_id", sa.Uuid(), nullable=False),
        sa.Column("invitee_email", sa.String(length=255), nullable=False),
        sa.Column("invitee_name", sa.String(length=150), nullable=True),
        sa.Column("relationship_label", sa.String(length=100), nullable=False),
        sa.Column("permission_level", sa.String(length=32), nullable=False),
        sa.Column("can_manage_memories", sa.Boolean(), server_default=sa.true(), nullable=False),
        sa.Column("can_manage_consents", sa.Boolean(), server_default=sa.false(), nullable=False),
        sa.Column("token", sa.String(length=128), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("responded_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("accepted_by_user_id", sa.Uuid(), nullable=True),
        sa.Column("note", sa.Text(), nullable=True),
        sa.ForeignKeyConstraint(
            ["accepted_by_user_id"],
            ["users.id"],
            name=op.f("fk_caregiver_invitations_accepted_by_user_id_users"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["invited_by_user_id"],
            ["users.id"],
            name=op.f("fk_caregiver_invitations_invited_by_user_id_users"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["patient_id"],
            ["patients.id"],
            name=op.f("fk_caregiver_invitations_patient_id_patients"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_caregiver_invitations")),
    )
    op.create_index(
        op.f("ix_caregiver_invitations_expires_at"),
        "caregiver_invitations",
        ["expires_at"],
        unique=False,
    )
    op.create_index(
        op.f("ix_caregiver_invitations_invited_by_user_id"),
        "caregiver_invitations",
        ["invited_by_user_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_caregiver_invitations_invitee_email"),
        "caregiver_invitations",
        ["invitee_email"],
        unique=False,
    )
    op.create_index(
        op.f("ix_caregiver_invitations_patient_id"),
        "caregiver_invitations",
        ["patient_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_caregiver_invitations_status"),
        "caregiver_invitations",
        ["status"],
        unique=False,
    )
    op.create_index(
        op.f("ix_caregiver_invitations_token"),
        "caregiver_invitations",
        ["token"],
        unique=True,
    )

    op.add_column(
        "memories",
        sa.Column(
            "workflow_stage",
            sa.String(length=32),
            server_default="approved",
            nullable=False,
        ),
    )
    op.add_column("memories", sa.Column("submitted_by_user_id", sa.Uuid(), nullable=True))
    op.add_column("memories", sa.Column("submitted_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("memories", sa.Column("reviewed_by_user_id", sa.Uuid(), nullable=True))
    op.add_column("memories", sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("memories", sa.Column("review_notes", sa.Text(), nullable=True))
    op.add_column("memories", sa.Column("rejection_reason", sa.Text(), nullable=True))
    op.create_index(
        op.f("ix_memories_workflow_stage"),
        "memories",
        ["workflow_stage"],
        unique=False,
    )
    with op.batch_alter_table("memories") as batch_op:
        batch_op.create_foreign_key(
            op.f("fk_memories_submitted_by_user_id_users"),
            "users",
            ["submitted_by_user_id"],
            ["id"],
            ondelete="SET NULL",
        )
        batch_op.create_foreign_key(
            op.f("fk_memories_reviewed_by_user_id_users"),
            "users",
            ["reviewed_by_user_id"],
            ["id"],
            ondelete="SET NULL",
        )

    op.add_column("voice_recordings", sa.Column("memory_id", sa.Uuid(), nullable=True))
    op.add_column(
        "voice_recordings",
        sa.Column("original_filename", sa.String(length=255), nullable=True),
    )
    op.add_column("voice_recordings", sa.Column("file_size_bytes", sa.Integer(), nullable=True))
    op.create_index(
        op.f("ix_voice_recordings_memory_id"),
        "voice_recordings",
        ["memory_id"],
        unique=False,
    )
    with op.batch_alter_table("voice_recordings") as batch_op:
        batch_op.create_foreign_key(
            op.f("fk_voice_recordings_memory_id_memories"),
            "memories",
            ["memory_id"],
            ["id"],
            ondelete="CASCADE",
        )


def downgrade() -> None:
    with op.batch_alter_table("voice_recordings") as batch_op:
        batch_op.drop_constraint(
            op.f("fk_voice_recordings_memory_id_memories"),
            type_="foreignkey",
        )
    op.drop_index(op.f("ix_voice_recordings_memory_id"), table_name="voice_recordings")
    op.drop_column("voice_recordings", "file_size_bytes")
    op.drop_column("voice_recordings", "original_filename")
    op.drop_column("voice_recordings", "memory_id")

    with op.batch_alter_table("memories") as batch_op:
        batch_op.drop_constraint(
            op.f("fk_memories_reviewed_by_user_id_users"),
            type_="foreignkey",
        )
        batch_op.drop_constraint(
            op.f("fk_memories_submitted_by_user_id_users"),
            type_="foreignkey",
        )
    op.drop_index(op.f("ix_memories_workflow_stage"), table_name="memories")
    op.drop_column("memories", "rejection_reason")
    op.drop_column("memories", "review_notes")
    op.drop_column("memories", "reviewed_at")
    op.drop_column("memories", "reviewed_by_user_id")
    op.drop_column("memories", "submitted_at")
    op.drop_column("memories", "submitted_by_user_id")
    op.drop_column("memories", "workflow_stage")

    op.drop_index(op.f("ix_caregiver_invitations_token"), table_name="caregiver_invitations")
    op.drop_index(op.f("ix_caregiver_invitations_status"), table_name="caregiver_invitations")
    op.drop_index(op.f("ix_caregiver_invitations_patient_id"), table_name="caregiver_invitations")
    op.drop_index(
        op.f("ix_caregiver_invitations_invitee_email"),
        table_name="caregiver_invitations",
    )
    op.drop_index(
        op.f("ix_caregiver_invitations_invited_by_user_id"),
        table_name="caregiver_invitations",
    )
    op.drop_index(op.f("ix_caregiver_invitations_expires_at"), table_name="caregiver_invitations")
    op.drop_table("caregiver_invitations")
