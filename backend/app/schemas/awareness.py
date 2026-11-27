"""Pydantic schemas for AI environmental awareness and object-memory linking."""

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, Field

from app.schemas.memory import MemoryRead


class BoundingBox(BaseModel):
    """Pixel and normalized bounding box coordinates for UI overlay rendering."""

    x1: int
    y1: int
    x2: int
    y2: int
    norm_x1: float = Field(ge=0.0, le=1.0)
    norm_y1: float = Field(ge=0.0, le=1.0)
    norm_x2: float = Field(ge=0.0, le=1.0)
    norm_y2: float = Field(ge=0.0, le=1.0)


class DetectedObjectItem(BaseModel):
    """Single detected object enriched with non-speculative contextual memories."""

    object_class: str
    raw_label: str
    confidence: float = Field(ge=0.0, le=1.0)
    bbox: BoundingBox
    detected_at: datetime
    crop_base64: str | None = None
    contextual_description: str
    is_safety_notice: bool = False
    related_memories: list[MemoryRead] = Field(default_factory=list)
    source_memory_ids: list[UUID] = Field(default_factory=list)


class EnvironmentalAwarenessResponse(BaseModel):
    """Response from analyzing a camera frame for everyday objects and approved memories."""

    patient_id: UUID
    frame_width: int
    frame_height: int
    analyzed_at: datetime
    model_name: str
    model_available: bool
    degraded: bool = False
    message: str
    frame_retained: bool = False
    detections: list[DetectedObjectItem] = Field(default_factory=list)
