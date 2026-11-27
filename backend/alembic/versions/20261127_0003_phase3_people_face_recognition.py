"""Phase 3 People Memory enrollment photos and consent-gated face embeddings.

Revision ID: 20261127_0003
Revises: 20261127_0002
Create Date: 2026-11-27 16:35:00
"""

from collections.abc import Sequence

from alembic import op
import sqlalchemy as sa

revision: str = "20261127_0003"
down_revision: str | Sequence[str] | None = "20261127_0002"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "family_members",
        sa.Column(
            "enrollment_consent_status",
            sa.String(length=32),
            server_default="pending",
            nullable=False,
        ),
    )
    op.add_column(
        "family_members",
        sa.Column("enrollment_consent_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        "family_members",
        sa.Column("enrolled_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        "family_members",
        sa.Column(
            "verification_status",
            sa.String(length=32),
            server_default="pending",
            nullable=False,
        ),
    )
    op.add_column("family_members", sa.Column("verified_by_user_id", sa.Uuid(), nullable=True))
    op.add_column(
        "family_members",
        sa.Column("verified_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        "family_members",
        sa.Column("embedding_count", sa.Integer(), server_default="0", nullable=False),
    )
    with op.batch_alter_table("family_members") as batch_op:
        batch_op.create_foreign_key(
            op.f("fk_family_members_verified_by_user_id_users"),
            "users",
            ["verified_by_user_id"],
            ["id"],
            ondelete="SET NULL",
        )
    op.create_index(
        op.f("ix_family_members_enrollment_consent_status"),
        "family_members",
        ["enrollment_consent_status"],
        unique=False,
    )
    op.create_index(
        op.f("ix_family_members_verification_status"),
        "family_members",
        ["verification_status"],
        unique=False,
    )

    op.create_table(
        "family_member_photos",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("family_member_id", sa.Uuid(), nullable=False),
        sa.Column("patient_id", sa.Uuid(), nullable=False),
        sa.Column("uploaded_by_user_id", sa.Uuid(), nullable=False),
        sa.Column("storage_key", sa.String(length=512), nullable=False),
        sa.Column("original_filename", sa.String(length=255), nullable=False),
        sa.Column("mime_type", sa.String(length=100), nullable=False),
        sa.Column("file_size_bytes", sa.Integer(), nullable=False),
        sa.Column("checksum_sha256", sa.String(length=64), nullable=False),
        sa.Column("is_approved", sa.Boolean(), nullable=False),
        sa.Column("quality_score", sa.Float(), nullable=True),
        sa.Column("quality_notes", sa.String(length=255), nullable=True),
        sa.ForeignKeyConstraint(
            ["family_member_id"],
            ["family_members.id"],
            name=op.f("fk_family_member_photos_family_member_id_family_members"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["patient_id"],
            ["patients.id"],
            name=op.f("fk_family_member_photos_patient_id_patients"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["uploaded_by_user_id"],
            ["users.id"],
            name=op.f("fk_family_member_photos_uploaded_by_user_id_users"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_family_member_photos")),
        sa.UniqueConstraint("storage_key", name=op.f("uq_family_member_photos_storage_key")),
    )
    op.create_index(
        op.f("ix_family_member_photos_family_member_id"),
        "family_member_photos",
        ["family_member_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_family_member_photos_patient_id"),
        "family_member_photos",
        ["patient_id"],
        unique=False,
    )

    op.create_table(
        "face_embeddings",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("family_member_id", sa.Uuid(), nullable=False),
        sa.Column("patient_id", sa.Uuid(), nullable=False),
        sa.Column("photo_id", sa.Uuid(), nullable=False),
        sa.Column("qdrant_point_id", sa.Uuid(), nullable=True),
        sa.Column("embedding_vector", sa.JSON(), nullable=False),
        sa.Column("model_name", sa.String(length=100), nullable=False),
        sa.Column("det_score", sa.Float(), nullable=False),
        sa.Column("quality_score", sa.Float(), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.ForeignKeyConstraint(
            ["family_member_id"],
            ["family_members.id"],
            name=op.f("fk_face_embeddings_family_member_id_family_members"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["patient_id"],
            ["patients.id"],
            name=op.f("fk_face_embeddings_patient_id_patients"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["photo_id"],
            ["family_member_photos.id"],
            name=op.f("fk_face_embeddings_photo_id_family_member_photos"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_face_embeddings")),
    )
    op.create_index(
        op.f("ix_face_embeddings_family_member_id"),
        "face_embeddings",
        ["family_member_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_face_embeddings_is_active"),
        "face_embeddings",
        ["is_active"],
        unique=False,
    )
    op.create_index(
        op.f("ix_face_embeddings_patient_id"),
        "face_embeddings",
        ["patient_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_face_embeddings_photo_id"),
        "face_embeddings",
        ["photo_id"],
        unique=True,
    )
    op.create_index(
        op.f("ix_face_embeddings_qdrant_point_id"),
        "face_embeddings",
        ["qdrant_point_id"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_table("face_embeddings")
    op.drop_table("family_member_photos")
    op.drop_index(op.f("ix_family_members_verification_status"), table_name="family_members")
    op.drop_index(op.f("ix_family_members_enrollment_consent_status"), table_name="family_members")
    with op.batch_alter_table("family_members") as batch_op:
        batch_op.drop_constraint(
            op.f("fk_family_members_verified_by_user_id_users"),
            type_="foreignkey",
        )
    op.drop_column("family_members", "embedding_count")
    op.drop_column("family_members", "verified_at")
    op.drop_column("family_members", "verified_by_user_id")
    op.drop_column("family_members", "verification_status")
    op.drop_column("family_members", "enrolled_at")
    op.drop_column("family_members", "enrollment_consent_at")
    op.drop_column("family_members", "enrollment_consent_status")
