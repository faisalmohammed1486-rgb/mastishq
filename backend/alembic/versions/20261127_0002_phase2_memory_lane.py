"""Phase 2 Memory Lane timeline, approximate date, and photograph metadata migration.

Revision ID: 20261127_0002
Revises: 20261127_0001
Create Date: 2026-11-27 16:22:00
"""

from collections.abc import Sequence

from alembic import op
import sqlalchemy as sa

revision: str = "20261127_0002"
down_revision: str | Sequence[str] | None = "20261127_0001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("memories", sa.Column("event_year", sa.Integer(), nullable=True))
    op.add_column(
        "memories",
        sa.Column(
            "date_precision",
            sa.String(length=32),
            server_default="unknown",
            nullable=False,
        ),
    )
    op.add_column(
        "memories",
        sa.Column("approximate_date_label", sa.String(length=120), nullable=True),
    )
    op.add_column(
        "memories",
        sa.Column("event_group", sa.String(length=120), nullable=True),
    )
    op.create_index(op.f("ix_memories_event_year"), "memories", ["event_year"], unique=False)
    op.create_index(op.f("ix_memories_event_group"), "memories", ["event_group"], unique=False)
    op.create_index(
        "ix_memories_patient_event_year",
        "memories",
        ["patient_id", "event_year"],
        unique=False,
    )

    op.alter_column("memory_images", "memory_id", existing_type=sa.Uuid(), nullable=True)
    op.add_column("memory_images", sa.Column("description", sa.Text(), nullable=True))
    op.add_column("memory_images", sa.Column("taken_date", sa.Date(), nullable=True))
    op.add_column(
        "memory_images",
        sa.Column("taken_date_label", sa.String(length=120), nullable=True),
    )

    op.create_table(
        "memory_image_family_members",
        sa.Column("memory_image_id", sa.Uuid(), nullable=False),
        sa.Column("family_member_id", sa.Uuid(), nullable=False),
        sa.ForeignKeyConstraint(
            ["family_member_id"],
            ["family_members.id"],
            name=op.f("fk_memory_image_family_members_family_member_id_family_members"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["memory_image_id"],
            ["memory_images.id"],
            name=op.f("fk_memory_image_family_members_memory_image_id_memory_images"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint(
            "memory_image_id",
            "family_member_id",
            name=op.f("pk_memory_image_family_members"),
        ),
    )


def downgrade() -> None:
    op.drop_table("memory_image_family_members")
    op.drop_column("memory_images", "taken_date_label")
    op.drop_column("memory_images", "taken_date")
    op.drop_column("memory_images", "description")
    op.alter_column("memory_images", "memory_id", existing_type=sa.Uuid(), nullable=False)

    op.drop_index("ix_memories_patient_event_year", table_name="memories")
    op.drop_index(op.f("ix_memories_event_group"), table_name="memories")
    op.drop_index(op.f("ix_memories_event_year"), table_name="memories")
    op.drop_column("memories", "event_group")
    op.drop_column("memories", "approximate_date_label")
    op.drop_column("memories", "date_precision")
    op.drop_column("memories", "event_year")
