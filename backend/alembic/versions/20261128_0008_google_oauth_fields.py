"""Add Google OAuth linking fields and nullable password_hash on users.

Revision ID: 20261128_0008
Revises: 20261127_0007
Create Date: 2026-11-28
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "20261128_0008"
down_revision: str | Sequence[str] | None = "20261127_0007"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("users", schema=None) as batch_op:
        batch_op.alter_column(
            "password_hash",
            existing_type=sa.String(length=255),
            nullable=True,
        )
        batch_op.add_column(
            sa.Column("google_sub", sa.String(length=255), nullable=True),
        )
        batch_op.add_column(
            sa.Column(
                "auth_provider",
                sa.String(length=32),
                server_default="local",
                nullable=False,
            ),
        )
        batch_op.create_index("ix_users_google_sub", ["google_sub"], unique=True)


def downgrade() -> None:
    with op.batch_alter_table("users", schema=None) as batch_op:
        batch_op.drop_index("ix_users_google_sub")
        batch_op.drop_column("auth_provider")
        batch_op.drop_column("google_sub")
        batch_op.alter_column(
            "password_hash",
            existing_type=sa.String(length=255),
            nullable=False,
        )
