"""Phase 5 Daily Life Companion schedules, details, acknowledgements, and notifications.

Revision ID: 20261127_0004
Revises: 20261127_0003
Create Date: 2026-11-27 16:58:00
"""

from collections.abc import Sequence

from alembic import op
import sqlalchemy as sa

revision: str = "20261127_0004"
down_revision: str | Sequence[str] | None = "20261127_0003"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "reminders",
        sa.Column("timezone", sa.String(length=64), server_default="UTC", nullable=False),
    )
    op.add_column(
        "reminders",
        sa.Column("is_paused", sa.Boolean(), server_default=sa.false(), nullable=False),
    )
    op.add_column(
        "reminders",
        sa.Column("grace_period_minutes", sa.Integer(), server_default="30", nullable=False),
    )
    op.add_column("reminders", sa.Column("start_date", sa.Date(), nullable=True))
    op.add_column("reminders", sa.Column("end_date", sa.Date(), nullable=True))
    op.create_index(op.f("ix_reminders_is_paused"), "reminders", ["is_paused"], unique=False)

    op.create_table(
        "companion_schedules",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("reminder_id", sa.Uuid(), nullable=False),
        sa.Column("patient_id", sa.Uuid(), nullable=False),
        sa.Column("frequency", sa.String(length=32), nullable=False),
        sa.Column("time_of_day", sa.Time(), nullable=False),
        sa.Column("days_of_week", sa.JSON(), nullable=False),
        sa.Column("specific_date", sa.Date(), nullable=True),
        sa.Column("timezone", sa.String(length=64), nullable=False),
        sa.Column("next_run_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_run_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(
            ["patient_id"],
            ["patients.id"],
            name=op.f("fk_companion_schedules_patient_id_patients"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["reminder_id"],
            ["reminders.id"],
            name=op.f("fk_companion_schedules_reminder_id_reminders"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_companion_schedules")),
    )
    op.create_index(
        op.f("ix_companion_schedules_next_run_at"),
        "companion_schedules",
        ["next_run_at"],
        unique=False,
    )
    op.create_index(
        op.f("ix_companion_schedules_patient_id"),
        "companion_schedules",
        ["patient_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_companion_schedules_reminder_id"),
        "companion_schedules",
        ["reminder_id"],
        unique=False,
    )

    op.create_table(
        "medication_reminders",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("reminder_id", sa.Uuid(), nullable=False),
        sa.Column("patient_id", sa.Uuid(), nullable=False),
        sa.Column("entered_by_user_id", sa.Uuid(), nullable=False),
        sa.Column("medication_name", sa.String(length=200), nullable=False),
        sa.Column("caregiver_dosage_note", sa.String(length=255), nullable=True),
        sa.Column("caregiver_instructions", sa.Text(), nullable=False),
        sa.ForeignKeyConstraint(
            ["entered_by_user_id"],
            ["users.id"],
            name=op.f("fk_medication_reminders_entered_by_user_id_users"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["patient_id"],
            ["patients.id"],
            name=op.f("fk_medication_reminders_patient_id_patients"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["reminder_id"],
            ["reminders.id"],
            name=op.f("fk_medication_reminders_reminder_id_reminders"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_medication_reminders")),
    )
    op.create_index(
        op.f("ix_medication_reminders_patient_id"),
        "medication_reminders",
        ["patient_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_medication_reminders_reminder_id"),
        "medication_reminders",
        ["reminder_id"],
        unique=True,
    )

    op.create_table(
        "appointments",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("reminder_id", sa.Uuid(), nullable=False),
        sa.Column("patient_id", sa.Uuid(), nullable=False),
        sa.Column("provider_or_location", sa.String(length=255), nullable=False),
        sa.Column("appointment_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.ForeignKeyConstraint(
            ["patient_id"],
            ["patients.id"],
            name=op.f("fk_appointments_patient_id_patients"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["reminder_id"],
            ["reminders.id"],
            name=op.f("fk_appointments_reminder_id_reminders"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_appointments")),
    )
    op.create_index(
        op.f("ix_appointments_appointment_at"), "appointments", ["appointment_at"], unique=False
    )
    op.create_index(op.f("ix_appointments_patient_id"), "appointments", ["patient_id"], unique=False)
    op.create_index(
        op.f("ix_appointments_reminder_id"), "appointments", ["reminder_id"], unique=True
    )

    op.create_table(
        "family_visits",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("reminder_id", sa.Uuid(), nullable=False),
        sa.Column("patient_id", sa.Uuid(), nullable=False),
        sa.Column("family_member_id", sa.Uuid(), nullable=True),
        sa.Column("visitor_name", sa.String(length=200), nullable=False),
        sa.Column("relationship_label", sa.String(length=100), nullable=True),
        sa.Column("visit_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.ForeignKeyConstraint(
            ["family_member_id"],
            ["family_members.id"],
            name=op.f("fk_family_visits_family_member_id_family_members"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["patient_id"],
            ["patients.id"],
            name=op.f("fk_family_visits_patient_id_patients"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["reminder_id"],
            ["reminders.id"],
            name=op.f("fk_family_visits_reminder_id_reminders"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_family_visits")),
    )
    op.create_index(op.f("ix_family_visits_patient_id"), "family_visits", ["patient_id"], unique=False)
    op.create_index(
        op.f("ix_family_visits_reminder_id"), "family_visits", ["reminder_id"], unique=True
    )
    op.create_index(op.f("ix_family_visits_visit_at"), "family_visits", ["visit_at"], unique=False)

    op.create_table(
        "acknowledgements",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("reminder_id", sa.Uuid(), nullable=False),
        sa.Column("patient_id", sa.Uuid(), nullable=False),
        sa.Column("scheduled_for", sa.DateTime(timezone=True), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("snoozed_until", sa.DateTime(timezone=True), nullable=True),
        sa.Column("snooze_count", sa.Integer(), nullable=False),
        sa.Column("acknowledged_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("acknowledged_by_user_id", sa.Uuid(), nullable=True),
        sa.Column("note", sa.String(length=500), nullable=True),
        sa.ForeignKeyConstraint(
            ["acknowledged_by_user_id"],
            ["users.id"],
            name=op.f("fk_acknowledgements_acknowledged_by_user_id_users"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["patient_id"],
            ["patients.id"],
            name=op.f("fk_acknowledgements_patient_id_patients"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["reminder_id"],
            ["reminders.id"],
            name=op.f("fk_acknowledgements_reminder_id_reminders"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_acknowledgements")),
    )
    op.create_index(
        op.f("ix_acknowledgements_patient_id"), "acknowledgements", ["patient_id"], unique=False
    )
    op.create_index(
        op.f("ix_acknowledgements_reminder_id"), "acknowledgements", ["reminder_id"], unique=False
    )
    op.create_index(
        op.f("ix_acknowledgements_scheduled_for"),
        "acknowledgements",
        ["scheduled_for"],
        unique=False,
    )
    op.create_index(op.f("ix_acknowledgements_status"), "acknowledgements", ["status"], unique=False)

    op.create_table(
        "caregiver_notifications",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("patient_id", sa.Uuid(), nullable=False),
        sa.Column("reminder_id", sa.Uuid(), nullable=False),
        sa.Column("acknowledgement_id", sa.Uuid(), nullable=True),
        sa.Column("recipient_user_id", sa.Uuid(), nullable=True),
        sa.Column("notification_type", sa.String(length=64), nullable=False),
        sa.Column("title", sa.String(length=255), nullable=False),
        sa.Column("message", sa.Text(), nullable=False),
        sa.Column("delivery_channel", sa.String(length=32), nullable=False),
        sa.Column("delivery_status", sa.String(length=32), nullable=False),
        sa.Column("delivered_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("read_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(
            ["acknowledgement_id"],
            ["acknowledgements.id"],
            name=op.f("fk_caregiver_notifications_acknowledgement_id_acknowledgements"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["patient_id"],
            ["patients.id"],
            name=op.f("fk_caregiver_notifications_patient_id_patients"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["recipient_user_id"],
            ["users.id"],
            name=op.f("fk_caregiver_notifications_recipient_user_id_users"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["reminder_id"],
            ["reminders.id"],
            name=op.f("fk_caregiver_notifications_reminder_id_reminders"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_caregiver_notifications")),
    )
    op.create_index(
        op.f("ix_caregiver_notifications_delivery_status"),
        "caregiver_notifications",
        ["delivery_status"],
        unique=False,
    )
    op.create_index(
        op.f("ix_caregiver_notifications_notification_type"),
        "caregiver_notifications",
        ["notification_type"],
        unique=False,
    )
    op.create_index(
        op.f("ix_caregiver_notifications_patient_id"),
        "caregiver_notifications",
        ["patient_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_caregiver_notifications_recipient_user_id"),
        "caregiver_notifications",
        ["recipient_user_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_caregiver_notifications_reminder_id"),
        "caregiver_notifications",
        ["reminder_id"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_table("caregiver_notifications")
    op.drop_table("acknowledgements")
    op.drop_table("family_visits")
    op.drop_table("appointments")
    op.drop_table("medication_reminders")
    op.drop_table("companion_schedules")
    op.drop_index(op.f("ix_reminders_is_paused"), table_name="reminders")
    op.drop_column("reminders", "end_date")
    op.drop_column("reminders", "start_date")
    op.drop_column("reminders", "grace_period_minutes")
    op.drop_column("reminders", "is_paused")
    op.drop_column("reminders", "timezone")
