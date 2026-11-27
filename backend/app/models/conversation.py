"""Memory Conversation ORM models: ConversationSession and ConversationTurn."""

from typing import TYPE_CHECKING, Any
from uuid import UUID

from sqlalchemy import JSON, Boolean, ForeignKey, String, Text, Uuid
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, TimestampMixin, UUIDPrimaryKeyMixin

if TYPE_CHECKING:
    from app.models.caregiver import Patient


class ConversationSession(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Patient-isolated conversational thread tracking memory Q&A turns."""

    __tablename__ = "conversation_sessions"

    patient_id: Mapped[UUID] = mapped_column(
        Uuid,
        ForeignKey("patients.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    created_by_user_id: Mapped[UUID] = mapped_column(
        Uuid,
        ForeignKey("users.id", ondelete="RESTRICT"),
        index=True,
        nullable=False,
    )
    title: Mapped[str] = mapped_column(String(255), default="Memory Conversation", nullable=False)
    is_archived: Mapped[bool] = mapped_column(Boolean, default=False, index=True, nullable=False)

    patient: Mapped["Patient"] = relationship("Patient", back_populates="conversation_sessions")
    turns: Mapped[list["ConversationTurn"]] = relationship(
        "ConversationTurn",
        back_populates="session",
        cascade="all, delete-orphan",
        order_by="ConversationTurn.created_at.asc()",
    )


class ConversationTurn(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Single grounded question-answer exchange referencing retrieved memory sources."""

    __tablename__ = "conversation_turns"

    session_id: Mapped[UUID] = mapped_column(
        Uuid,
        ForeignKey("conversation_sessions.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    patient_id: Mapped[UUID] = mapped_column(
        Uuid,
        ForeignKey("patients.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    user_id: Mapped[UUID] = mapped_column(
        Uuid,
        ForeignKey("users.id", ondelete="RESTRICT"),
        index=True,
        nullable=False,
    )
    input_mode: Mapped[str] = mapped_column(String(16), default="text", nullable=False)
    question_text: Mapped[str] = mapped_column(Text, nullable=False)
    rewritten_query: Mapped[str | None] = mapped_column(Text, nullable=True)
    answer_text: Mapped[str] = mapped_column(Text, nullable=False)
    source_memory_ids: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    evidence_snippets: Mapped[list[dict[str, Any]]] = mapped_column(
        JSON, default=list, nullable=False
    )
    insufficient_evidence: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    safety_flagged: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    safety_reason: Mapped[str | None] = mapped_column(String(64), nullable=True)
    hallucination_rejected: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    degraded_fallback: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    model_name: Mapped[str] = mapped_column(
        String(100), default="deterministic-grounded", nullable=False
    )

    session: Mapped["ConversationSession"] = relationship(
        "ConversationSession",
        back_populates="turns",
    )
