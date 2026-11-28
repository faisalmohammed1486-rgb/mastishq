"""Add permanent patient share codes and caregiver access requests.

Revision ID: 20261128_0009
Revises: 20261128_0008
Create Date: 2026-11-28
"""

from __future__ import annotations

import secrets
from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "20261128_0009"
down_revision: str | Sequence[str] | None = "20261128_0008"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _new_share_code() -> str:
    alphabet = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
    value = "".join(secrets.choice(alphabet) for _ in range(16))
    return f"MSH-{value[:4]}-{value[4:8]}-{value[8:12]}-{value[12:]}"


def upgrade() -> None:
    op.add_column("patients", sa.Column("share_code", sa.String(length=32), nullable=True))
    connection = op.get_bind()
    patient_ids = connection.execute(sa.text("SELECT id FROM patients")).scalars().all()
    used_codes: set[str] = set()
    for patient_id in patient_ids:
        code = _new_share_code()
        while code in used_codes:
            code = _new_share_code()
        used_codes.add(code)
        connection.execute(
            sa.text("UPDATE patients SET share_code = :share_code WHERE id = :patient_id"),
            {"share_code": code, "patient_id": patient_id},
        )

    with op.batch_alter_table("patients", schema=None) as batch_op:
        batch_op.alter_column(
            "share_code",
            existing_type=sa.String(length=32),
            nullable=False,
        )
    op.create_index("ix_patients_share_code", "patients", ["share_code"], unique=True)

    op.create_table(
        "patient_access_requests",
        sa.Column("patient_id", sa.Uuid(), nullable=False),
        sa.Column("requester_user_id", sa.Uuid(), nullable=False),
        sa.Column("relationship_label", sa.String(length=100), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("reviewed_by_user_id", sa.Uuid(), nullable=True),
        sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("review_note", sa.Text(), nullable=True),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["patient_id"], ["patients.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["requester_user_id"], ["users.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["reviewed_by_user_id"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "patient_id",
            "requester_user_id",
            name="uq_patient_access_requests_patient_requester",
        ),
    )
    op.create_index(
        "ix_patient_access_requests_patient_id",
        "patient_access_requests",
        ["patient_id"],
    )
    op.create_index(
        "ix_patient_access_requests_requester_user_id",
        "patient_access_requests",
        ["requester_user_id"],
    )
    op.create_index(
        "ix_patient_access_requests_status",
        "patient_access_requests",
        ["status"],
    )


def downgrade() -> None:
    op.drop_index("ix_patient_access_requests_status", table_name="patient_access_requests")
    op.drop_index(
        "ix_patient_access_requests_requester_user_id",
        table_name="patient_access_requests",
    )
    op.drop_index("ix_patient_access_requests_patient_id", table_name="patient_access_requests")
    op.drop_table("patient_access_requests")
    op.drop_index("ix_patients_share_code", table_name="patients")
    with op.batch_alter_table("patients", schema=None) as batch_op:
        batch_op.drop_column("share_code")
