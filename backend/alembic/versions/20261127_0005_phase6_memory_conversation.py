"""Phase 6 Memory Conversation sessions and turns.

Revision ID: 20261127_0005
Revises: 20261127_0004
Create Date: 2026-11-27 18:05:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "20261127_0005"
down_revision: str | Sequence[str] | None = "20261127_0004"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "conversation_sessions",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("patient_id", sa.Uuid(), nullable=False),
        sa.Column("created_by_user_id", sa.Uuid(), nullable=False),
        sa.Column("title", sa.String(length=255), nullable=False),
        sa.Column("is_archived", sa.Boolean(), server_default=sa.false(), nullable=False),
        sa.ForeignKeyConstraint(
            ["created_by_user_id"],
            ["users.id"],
            name=op.f("fk_conversation_sessions_created_by_user_id_users"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["patient_id"],
            ["patients.id"],
            name=op.f("fk_conversation_sessions_patient_id_patients"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_conversation_sessions")),
    )
    op.create_index(
        op.f("ix_conversation_sessions_created_by_user_id"),
        "conversation_sessions",
        ["created_by_user_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_conversation_sessions_is_archived"),
        "conversation_sessions",
        ["is_archived"],
        unique=False,
    )
    op.create_index(
        op.f("ix_conversation_sessions_patient_id"),
        "conversation_sessions",
        ["patient_id"],
        unique=False,
    )

    op.create_table(
        "conversation_turns",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("session_id", sa.Uuid(), nullable=False),
        sa.Column("patient_id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("input_mode", sa.String(length=16), nullable=False),
        sa.Column("question_text", sa.Text(), nullable=False),
        sa.Column("rewritten_query", sa.Text(), nullable=True),
        sa.Column("answer_text", sa.Text(), nullable=False),
        sa.Column("source_memory_ids", sa.JSON(), nullable=False),
        sa.Column("evidence_snippets", sa.JSON(), nullable=False),
        sa.Column("insufficient_evidence", sa.Boolean(), server_default=sa.false(), nullable=False),
        sa.Column("safety_flagged", sa.Boolean(), server_default=sa.false(), nullable=False),
        sa.Column("safety_reason", sa.String(length=64), nullable=True),
        sa.Column(
            "hallucination_rejected", sa.Boolean(), server_default=sa.false(), nullable=False
        ),
        sa.Column("degraded_fallback", sa.Boolean(), server_default=sa.false(), nullable=False),
        sa.Column("model_name", sa.String(length=100), nullable=False),
        sa.ForeignKeyConstraint(
            ["patient_id"],
            ["patients.id"],
            name=op.f("fk_conversation_turns_patient_id_patients"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["session_id"],
            ["conversation_sessions.id"],
            name=op.f("fk_conversation_turns_session_id_conversation_sessions"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_conversation_turns_user_id_users"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_conversation_turns")),
    )
    op.create_index(
        op.f("ix_conversation_turns_patient_id"),
        "conversation_turns",
        ["patient_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_conversation_turns_session_id"),
        "conversation_turns",
        ["session_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_conversation_turns_user_id"),
        "conversation_turns",
        ["user_id"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index(op.f("ix_conversation_turns_user_id"), table_name="conversation_turns")
    op.drop_index(op.f("ix_conversation_turns_session_id"), table_name="conversation_turns")
    op.drop_index(op.f("ix_conversation_turns_patient_id"), table_name="conversation_turns")
    op.drop_table("conversation_turns")

    op.drop_index(op.f("ix_conversation_sessions_patient_id"), table_name="conversation_sessions")
    op.drop_index(op.f("ix_conversation_sessions_is_archived"), table_name="conversation_sessions")
    op.drop_index(
        op.f("ix_conversation_sessions_created_by_user_id"),
        table_name="conversation_sessions",
    )
    op.drop_table("conversation_sessions")
