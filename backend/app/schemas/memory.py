"""Pydantic schemas for memories, categories, photographs, timeline, narration, and retrieval."""

from datetime import date, datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from app.models.enums import ConsentStatus, SyncStatus, VerificationStatus


class MemoryCategoryRead(BaseModel):
    """Memory category metadata."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    slug: str
    name: str
    description: str | None = None
    is_system: bool


class RelatedPersonSummary(BaseModel):
    """Summary of a linked family member."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    full_name: str
    relationship_to_patient: str


class MemoryImageRead(BaseModel):
    """Stored photograph metadata attached to or linkable with a memory."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    memory_id: UUID | None = None
    patient_id: UUID
    original_filename: str
    mime_type: str
    file_size_bytes: int
    checksum_sha256: str
    caption: str | None = None
    description: str | None = None
    taken_date: date | None = None
    taken_date_label: str | None = None
    tagged_family_members: list[RelatedPersonSummary] = Field(default_factory=list)
    created_at: datetime


class PhotographUpdateRequest(BaseModel):
    """Caregiver-authored metadata update for an uploaded photograph."""

    caption: str | None = Field(default=None, max_length=255)
    description: str | None = Field(default=None, max_length=2000)
    taken_date: date | None = None
    taken_date_label: str | None = Field(default=None, max_length=120)
    family_member_ids: list[UUID] | None = None


class PhotographLinkRequest(BaseModel):
    """Link an existing photograph to an existing memory of the same patient."""

    memory_id: UUID


class MemoryCreate(BaseModel):
    """Create a memory for a specific patient."""

    title: str = Field(min_length=2, max_length=255)
    description: str = Field(min_length=3, max_length=10000)
    category_slug: str = Field(min_length=2, max_length=64)
    event_date: date | None = None
    event_year: int | None = Field(default=None, ge=1850, le=2100)
    date_precision: Literal["exact", "approximate", "unknown"] | None = None
    approximate_date_label: str | None = Field(default=None, max_length=120)
    event_group: str | None = Field(default=None, max_length=120)
    related_people_names: list[str] = Field(default_factory=list)
    family_member_ids: list[UUID] = Field(default_factory=list)
    consent_status: ConsentStatus = Field(default=ConsentStatus.GRANTED)


class MemoryUpdate(BaseModel):
    """Partial update payload for a memory."""

    title: str | None = Field(default=None, min_length=2, max_length=255)
    description: str | None = Field(default=None, min_length=3, max_length=10000)
    category_slug: str | None = Field(default=None, min_length=2, max_length=64)
    event_date: date | None = None
    event_year: int | None = Field(default=None, ge=1850, le=2100)
    date_precision: Literal["exact", "approximate", "unknown"] | None = None
    approximate_date_label: str | None = Field(default=None, max_length=120)
    event_group: str | None = Field(default=None, max_length=120)
    related_people_names: list[str] | None = None
    family_member_ids: list[UUID] | None = None
    consent_status: ConsentStatus | None = None


class MemoryVerifyRequest(BaseModel):
    """Caregiver verification action on a memory."""

    verification_status: VerificationStatus


class MemoryRead(BaseModel):
    """Complete memory record with category, related people, images, and timeline metadata."""

    id: UUID
    patient_id: UUID
    contributor_id: UUID
    category: MemoryCategoryRead
    title: str
    description: str
    event_date: date | None = None
    event_year: int | None = None
    date_precision: str
    approximate_date_label: str | None = None
    event_group: str | None = None
    related_people_names: list[str]
    related_family_members: list[RelatedPersonSummary]
    verification_status: str
    verified_by_user_id: UUID | None = None
    verified_at: datetime | None = None
    consent_status: str
    qdrant_point_id: UUID | None = None
    sync_status: SyncStatus | str
    images: list[MemoryImageRead]
    created_at: datetime
    updated_at: datetime


class MemorySearchHit(BaseModel):
    """Unified retrieval result containing source ID, relevance metadata, and memory record."""

    source_id: UUID
    score: float
    match_reasons: list[str]
    memory: MemoryRead


class MemorySearchResponse(BaseModel):
    """Response envelope for unified keyword/semantic/filtered memory search."""

    patient_id: UUID
    query: str | None = None
    mode: Literal["hybrid", "semantic", "keyword"]
    total: int
    degraded_semantic: bool = False
    results: list[MemorySearchHit]


class MemorySyncResponse(BaseModel):
    """Result summary from synchronizing a patient's memories with Qdrant."""

    patient_id: UUID
    indexed_count: int
    removed_count: int
    failed_count: int
    collection_name: str


class TimelineGroup(BaseModel):
    """Grouped chronological bucket (year, event, or flat timeline) in Memory Lane."""

    group_key: str
    label: str
    memories: list[MemoryRead]


class TimelineResponse(BaseModel):
    """Chronological Memory Lane timeline for a patient."""

    patient_id: UUID
    group_by: Literal["year", "event", "chronological"]
    order: Literal["desc", "asc"]
    total_memories: int
    degraded_semantic: bool = False
    groups: list[TimelineGroup]


class NarrationFact(BaseModel):
    """Explicitly supplied fact passed to AI narration."""

    label: str
    value: str


class MemoryNarrationResponse(BaseModel):
    """Grounded short memory narrative strictly derived from approved memory facts."""

    patient_id: UUID
    source_memory_ids: list[UUID]
    narration: str
    model_name: str
    degraded_fallback: bool
    supplied_facts: list[NarrationFact]
