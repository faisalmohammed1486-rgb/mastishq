"""Pydantic schemas for Phase 6 Memory Conversation RAG and Speech endpoints."""

from datetime import date, datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class EvidenceMemorySource(BaseModel):
    """Verified patient memory card cited as evidence for a conversation response."""

    model_config = ConfigDict(from_attributes=True)

    memory_id: UUID
    title: str
    description: str
    category_name: str | None = None
    event_date: date | None = None
    event_year: int | None = None
    approximate_date_label: str | None = None
    related_people: list[str] = Field(default_factory=list)
    score: float = 0.0
    match_reasons: list[str] = Field(default_factory=list)
    primary_image_id: UUID | None = None


class SpeechSynthesisPayload(BaseModel):
    """Spoken output metadata returned when voice playback is requested."""

    mode: Literal["audio_bytes", "browser_speech_synthesis", "unavailable"]
    provider: str
    mime_type: str | None = None
    audio_base64: str | None = None
    message: str | None = None


class ConversationAskRequest(BaseModel):
    """Payload to ask a memory question in text mode."""

    question: str = Field(min_length=1, max_length=1500)
    session_id: UUID | None = None
    speak: bool = False
    top_k: int = Field(default=5, ge=1, le=10)


class ConversationTurnRead(BaseModel):
    """Persisted grounded Q&A turn returned to the frontend."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    session_id: UUID
    patient_id: UUID
    user_id: UUID
    input_mode: Literal["text", "voice"]
    question_text: str
    rewritten_query: str | None = None
    answer_text: str
    source_memory_ids: list[UUID] = Field(default_factory=list)
    sources: list[EvidenceMemorySource] = Field(default_factory=list)
    insufficient_evidence: bool = False
    safety_flagged: bool = False
    safety_reason: str | None = None
    hallucination_rejected: bool = False
    degraded_fallback: bool = False
    model_name: str
    speech: SpeechSynthesisPayload | None = None
    created_at: datetime


class ConversationSessionSummary(BaseModel):
    """Compact summary for listing patient conversation history sessions."""

    id: UUID
    patient_id: UUID
    title: str
    is_archived: bool
    turn_count: int
    last_question: str | None = None
    created_at: datetime
    updated_at: datetime


class ConversationSessionDetail(BaseModel):
    """Full conversation session including ordered Q&A turns."""

    id: UUID
    patient_id: UUID
    title: str
    is_archived: bool
    created_at: datetime
    updated_at: datetime
    turns: list[ConversationTurnRead] = Field(default_factory=list)


class ConversationHistoryResponse(BaseModel):
    """Response listing conversation sessions and an optional selected session thread."""

    patient_id: UUID
    sessions: list[ConversationSessionSummary] = Field(default_factory=list)
    active_session: ConversationSessionDetail | None = None


class RepeatSpeechRequest(BaseModel):
    """Optional parameters for repeating an existing conversation response."""

    language: str | None = Field(default=None, max_length=16)


class RepeatSpeechResponse(BaseModel):
    """Spoken audio payload for repeating an existing assistant answer."""

    turn_id: UUID
    patient_id: UUID
    text: str
    speech: SpeechSynthesisPayload
