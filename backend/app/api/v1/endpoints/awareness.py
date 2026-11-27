"""Async AI environmental awareness endpoints."""

import asyncio
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, File, Form, UploadFile

from app.api.deps import get_awareness_service, get_current_user
from app.models import User
from app.schemas.awareness import EnvironmentalAwarenessResponse
from app.services.awareness_service import EnvironmentalAwarenessService

router = APIRouter(prefix="/patients/{patient_id}/awareness", tags=["Environmental Awareness"])


@router.post(
    "/analyze",
    response_model=EnvironmentalAwarenessResponse,
    summary="Analyze a camera frame for everyday objects and verified memory cues",
)
async def analyze_environment_frame(
    patient_id: UUID,
    frame: Annotated[UploadFile, File(...)],
    current_user: Annotated[User, Depends(get_current_user)],
    awareness_service: Annotated[EnvironmentalAwarenessService, Depends(get_awareness_service)],
    include_crops: Annotated[bool, Form()] = False,
) -> EnvironmentalAwarenessResponse:
    """Detect objects asynchronously in memory and link approved memories without speculation."""
    frame_bytes = await frame.read()
    return await asyncio.to_thread(
        awareness_service.analyze_frame,
        user=current_user,
        patient_id=patient_id,
        frame_bytes=frame_bytes,
        include_crops=include_crops,
    )
