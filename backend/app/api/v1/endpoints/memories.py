"""Memory CRUD, photograph management, timeline, narration, Qdrant sync, and search endpoints."""

from datetime import date
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, File, Form, Query, Response, UploadFile, status
from sqlalchemy.orm import Session

from app.api.deps import (
    get_current_user,
    get_db,
    get_memory_service,
    get_narration_service,
    get_qdrant_store,
    get_retrieval_service,
    get_timeline_service,
)
from app.models import User
from app.models.enums import VerificationStatus
from app.schemas.memory import (
    MemoryCategoryRead,
    MemoryCreate,
    MemoryImageRead,
    MemoryNarrationResponse,
    MemoryRead,
    MemorySearchResponse,
    MemorySyncResponse,
    MemoryUpdate,
    MemoryVerifyRequest,
    PhotographLinkRequest,
    PhotographUpdateRequest,
    TimelineResponse,
)
from app.services.authorization_service import AuthorizationService
from app.services.memory_service import MemoryService
from app.services.narration_service import MemoryNarrationService
from app.services.qdrant_service import QdrantMemoryStore
from app.services.retrieval_service import MemoryRetrievalService
from app.services.timeline_service import TimelineService

router = APIRouter(tags=["Memory Engine & Memory Lane"])


def _parse_uuid_csv(raw: str | None) -> list[UUID]:
    if not raw or not raw.strip():
        return []
    return [UUID(item.strip()) for item in raw.split(",") if item.strip()]


@router.get(
    "/memory-categories",
    response_model=list[MemoryCategoryRead],
    summary="List available memory categories",
)
async def list_memory_categories(
    memory_service: Annotated[MemoryService, Depends(get_memory_service)],
) -> list[MemoryCategoryRead]:
    """Return all system and custom memory categories."""
    return [MemoryCategoryRead.model_validate(c) for c in memory_service.list_categories()]


@router.get(
    "/patients/{patient_id}/timeline",
    response_model=TimelineResponse,
    summary="Get chronological Memory Lane timeline",
)
async def get_patient_timeline(
    patient_id: UUID,
    current_user: Annotated[User, Depends(get_current_user)],
    timeline_service: Annotated[TimelineService, Depends(get_timeline_service)],
    group_by: Annotated[Literal["year", "event", "chronological"], Query()] = "year",
    order: Annotated[Literal["desc", "asc"], Query()] = "desc",
    q: Annotated[str | None, Query(max_length=500)] = None,
    category: Annotated[str | None, Query()] = None,
    person: Annotated[str | None, Query(max_length=200)] = None,
    year: Annotated[int | None, Query(ge=1850, le=2100)] = None,
    include_unknown_dates: Annotated[bool, Query()] = True,
    include_unverified: Annotated[bool, Query()] = False,
) -> TimelineResponse:
    """Return patient memories grouped by year, event, or flat chronology."""
    return timeline_service.get_timeline(
        user=current_user,
        patient_id=patient_id,
        group_by=group_by,
        order=order,
        query=q,
        category_slug=category,
        person=person,
        year=year,
        include_unknown_dates=include_unknown_dates,
        include_unverified=include_unverified,
    )


@router.get(
    "/patients/{patient_id}/memories",
    response_model=list[MemoryRead],
    summary="List memories for a patient",
)
async def list_memories(
    patient_id: UUID,
    current_user: Annotated[User, Depends(get_current_user)],
    memory_service: Annotated[MemoryService, Depends(get_memory_service)],
    category: Annotated[str | None, Query()] = None,
    verification_status: Annotated[VerificationStatus | None, Query()] = None,
) -> list[MemoryRead]:
    """List patient memories with role-based verification filtering."""
    memories = memory_service.list_memories(
        user=current_user,
        patient_id=patient_id,
        category_slug=category,
        verification_status=verification_status,
    )
    return [MemoryRead.model_validate(m, from_attributes=True) for m in memories]


@router.get(
    "/patients/{patient_id}/memories/search",
    response_model=MemorySearchResponse,
    summary="Unified keyword, semantic, person, date, and category search",
)
async def search_memories(
    patient_id: UUID,
    current_user: Annotated[User, Depends(get_current_user)],
    retrieval_service: Annotated[MemoryRetrievalService, Depends(get_retrieval_service)],
    q: Annotated[str | None, Query(max_length=500)] = None,
    mode: Annotated[Literal["hybrid", "semantic", "keyword"], Query()] = "hybrid",
    category: Annotated[str | None, Query()] = None,
    person: Annotated[str | None, Query(max_length=200)] = None,
    date_from: Annotated[date | None, Query()] = None,
    date_to: Annotated[date | None, Query()] = None,
    include_unverified: Annotated[bool, Query()] = False,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
) -> MemorySearchResponse:
    """Search patient memories across keyword, semantic, person, date, and category filters."""
    return retrieval_service.search(
        user=current_user,
        patient_id=patient_id,
        query=q,
        mode=mode,
        category_slug=category,
        person=person,
        date_from=date_from,
        date_to=date_to,
        include_unverified=include_unverified,
        limit=limit,
    )


@router.post(
    "/patients/{patient_id}/memories/sync",
    response_model=MemorySyncResponse,
    summary="Synchronize patient memories between PostgreSQL and Qdrant",
)
async def sync_patient_memories(
    patient_id: UUID,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
    qdrant: Annotated[QdrantMemoryStore, Depends(get_qdrant_store)],
) -> MemorySyncResponse:
    """Re-index eligible patient memories in Qdrant and remove ineligible entries."""
    AuthorizationService(db).resolve_patient_access(
        user=current_user, patient_id=patient_id, requirement="manage_memories"
    )
    indexed, removed, failed = qdrant.sync_patient_memories(db, patient_id)
    return MemorySyncResponse(
        patient_id=patient_id,
        indexed_count=indexed,
        removed_count=removed,
        failed_count=failed,
        collection_name=qdrant.collection_name,
    )


@router.post(
    "/patients/{patient_id}/memories",
    response_model=MemoryRead,
    status_code=status.HTTP_201_CREATED,
    summary="Create a patient memory",
)
async def create_memory(
    patient_id: UUID,
    payload: MemoryCreate,
    current_user: Annotated[User, Depends(get_current_user)],
    memory_service: Annotated[MemoryService, Depends(get_memory_service)],
) -> MemoryRead:
    """Create a memory and index it in Qdrant when consented."""
    memory = memory_service.create_memory(
        user=current_user,
        patient_id=patient_id,
        payload=payload,
    )
    return MemoryRead.model_validate(memory, from_attributes=True)


@router.get(
    "/patients/{patient_id}/memories/{memory_id}",
    response_model=MemoryRead,
    summary="Get a specific patient memory",
)
async def get_memory(
    patient_id: UUID,
    memory_id: UUID,
    current_user: Annotated[User, Depends(get_current_user)],
    memory_service: Annotated[MemoryService, Depends(get_memory_service)],
) -> MemoryRead:
    """Fetch a single memory after checking patient-level authorization."""
    memory = memory_service.get_memory(
        user=current_user,
        patient_id=patient_id,
        memory_id=memory_id,
    )
    return MemoryRead.model_validate(memory, from_attributes=True)


@router.patch(
    "/patients/{patient_id}/memories/{memory_id}",
    response_model=MemoryRead,
    summary="Update a patient memory",
)
async def update_memory(
    patient_id: UUID,
    memory_id: UUID,
    payload: MemoryUpdate,
    current_user: Annotated[User, Depends(get_current_user)],
    memory_service: Annotated[MemoryService, Depends(get_memory_service)],
) -> MemoryRead:
    """Update a memory and synchronize Qdrant."""
    memory = memory_service.update_memory(
        user=current_user,
        patient_id=patient_id,
        memory_id=memory_id,
        payload=payload,
    )
    return MemoryRead.model_validate(memory, from_attributes=True)


@router.post(
    "/patients/{patient_id}/memories/{memory_id}/verify",
    response_model=MemoryRead,
    summary="Verify or reject a memory",
)
async def verify_memory(
    patient_id: UUID,
    memory_id: UUID,
    payload: MemoryVerifyRequest,
    current_user: Annotated[User, Depends(get_current_user)],
    memory_service: Annotated[MemoryService, Depends(get_memory_service)],
) -> MemoryRead:
    """Approve or reject a submitted memory (primary caregiver or admin)."""
    memory = memory_service.verify_memory(
        user=current_user,
        patient_id=patient_id,
        memory_id=memory_id,
        payload=payload,
    )
    return MemoryRead.model_validate(memory, from_attributes=True)


@router.post(
    "/patients/{patient_id}/memories/{memory_id}/narrate",
    response_model=MemoryNarrationResponse,
    summary="Generate grounded narrative from approved memory facts",
)
async def narrate_memory(
    patient_id: UUID,
    memory_id: UUID,
    current_user: Annotated[User, Depends(get_current_user)],
    narration_service: Annotated[MemoryNarrationService, Depends(get_narration_service)],
) -> MemoryNarrationResponse:
    """Generate a short, strictly fact-grounded narrative using Groq or fallback."""
    return narration_service.narrate_memory(
        user=current_user,
        patient_id=patient_id,
        memory_id=memory_id,
    )


@router.delete(
    "/patients/{patient_id}/memories/{memory_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete a patient memory",
)
async def delete_memory(
    patient_id: UUID,
    memory_id: UUID,
    current_user: Annotated[User, Depends(get_current_user)],
    memory_service: Annotated[MemoryService, Depends(get_memory_service)],
) -> None:
    """Delete a memory from PostgreSQL, object storage, and Qdrant."""
    memory_service.delete_memory(
        user=current_user,
        patient_id=patient_id,
        memory_id=memory_id,
    )


@router.post(
    "/patients/{patient_id}/memories/{memory_id}/images",
    response_model=MemoryImageRead,
    status_code=status.HTTP_201_CREATED,
    summary="Upload a photograph attachment for a memory",
)
async def upload_memory_image(
    patient_id: UUID,
    memory_id: UUID,
    current_user: Annotated[User, Depends(get_current_user)],
    memory_service: Annotated[MemoryService, Depends(get_memory_service)],
    file: Annotated[UploadFile, File(...)],
    caption: Annotated[str | None, Form(max_length=255)] = None,
    description: Annotated[str | None, Form(max_length=2000)] = None,
    taken_date: Annotated[date | None, Form()] = None,
    taken_date_label: Annotated[str | None, Form(max_length=120)] = None,
    family_member_ids: Annotated[str | None, Form()] = None,
) -> MemoryImageRead:
    """Validate and securely store a memory photograph with caregiver metadata."""
    content = await file.read()
    image = memory_service.attach_image(
        user=current_user,
        patient_id=patient_id,
        memory_id=memory_id,
        filename=file.filename or "image",
        content=content,
        mime_type=file.content_type or "application/octet-stream",
        caption=caption,
        description=description,
        taken_date=taken_date,
        taken_date_label=taken_date_label,
        family_member_ids=_parse_uuid_csv(family_member_ids),
    )
    return MemoryImageRead.model_validate(image, from_attributes=True)


@router.get(
    "/patients/{patient_id}/memories/{memory_id}/images/{image_id}",
    summary="Download a patient-authorized memory image",
)
async def download_memory_image(
    patient_id: UUID,
    memory_id: UUID,
    image_id: UUID,
    current_user: Annotated[User, Depends(get_current_user)],
    memory_service: Annotated[MemoryService, Depends(get_memory_service)],
) -> Response:
    """Serve a stored memory image after enforcing patient-level authorization."""
    image, content = memory_service.get_image_content(
        user=current_user,
        patient_id=patient_id,
        memory_id=memory_id,
        image_id=image_id,
    )
    return Response(
        content=content,
        media_type=image.mime_type,
        headers={
            "Content-Disposition": f'inline; filename="{image.original_filename}"',
            "X-Content-Type-Options": "nosniff",
        },
    )


@router.get(
    "/patients/{patient_id}/photographs",
    response_model=list[MemoryImageRead],
    summary="List photographs for a patient",
)
async def list_photographs(
    patient_id: UUID,
    current_user: Annotated[User, Depends(get_current_user)],
    memory_service: Annotated[MemoryService, Depends(get_memory_service)],
) -> list[MemoryImageRead]:
    """List stored photographs for a patient."""
    images = memory_service.list_photographs(user=current_user, patient_id=patient_id)
    return [MemoryImageRead.model_validate(img, from_attributes=True) for img in images]


@router.post(
    "/patients/{patient_id}/photographs",
    response_model=MemoryImageRead,
    status_code=status.HTTP_201_CREATED,
    summary="Upload a patient photograph with optional memory link",
)
async def upload_photograph(
    patient_id: UUID,
    current_user: Annotated[User, Depends(get_current_user)],
    memory_service: Annotated[MemoryService, Depends(get_memory_service)],
    file: Annotated[UploadFile, File(...)],
    memory_id: Annotated[UUID | None, Form()] = None,
    caption: Annotated[str | None, Form(max_length=255)] = None,
    description: Annotated[str | None, Form(max_length=2000)] = None,
    taken_date: Annotated[date | None, Form()] = None,
    taken_date_label: Annotated[str | None, Form(max_length=120)] = None,
    family_member_ids: Annotated[str | None, Form()] = None,
) -> MemoryImageRead:
    """Upload a photograph and optionally link it to an existing memory."""
    content = await file.read()
    image = memory_service.attach_image(
        user=current_user,
        patient_id=patient_id,
        memory_id=memory_id,
        filename=file.filename or "photograph",
        content=content,
        mime_type=file.content_type or "application/octet-stream",
        caption=caption,
        description=description,
        taken_date=taken_date,
        taken_date_label=taken_date_label,
        family_member_ids=_parse_uuid_csv(family_member_ids),
    )
    return MemoryImageRead.model_validate(image, from_attributes=True)


@router.get(
    "/patients/{patient_id}/photographs/{image_id}",
    summary="Download a patient-authorized photograph",
)
async def download_photograph(
    patient_id: UUID,
    image_id: UUID,
    current_user: Annotated[User, Depends(get_current_user)],
    memory_service: Annotated[MemoryService, Depends(get_memory_service)],
) -> Response:
    """Serve a stored patient photograph after enforcing authorization."""
    image, content = memory_service.get_image_content(
        user=current_user,
        patient_id=patient_id,
        image_id=image_id,
    )
    return Response(
        content=content,
        media_type=image.mime_type,
        headers={
            "Content-Disposition": f'inline; filename="{image.original_filename}"',
            "X-Content-Type-Options": "nosniff",
        },
    )


@router.patch(
    "/patients/{patient_id}/photographs/{image_id}",
    response_model=MemoryImageRead,
    summary="Update caregiver-authored photograph metadata",
)
async def update_photograph(
    patient_id: UUID,
    image_id: UUID,
    payload: PhotographUpdateRequest,
    current_user: Annotated[User, Depends(get_current_user)],
    memory_service: Annotated[MemoryService, Depends(get_memory_service)],
) -> MemoryImageRead:
    """Update caption, description, dates, and tagged family members on a photograph."""
    image = memory_service.update_photograph(
        user=current_user,
        patient_id=patient_id,
        image_id=image_id,
        payload=payload,
    )
    return MemoryImageRead.model_validate(image, from_attributes=True)


@router.post(
    "/patients/{patient_id}/photographs/{image_id}/link",
    response_model=MemoryImageRead,
    summary="Link an existing photograph to an existing memory",
)
async def link_photograph(
    patient_id: UUID,
    image_id: UUID,
    payload: PhotographLinkRequest,
    current_user: Annotated[User, Depends(get_current_user)],
    memory_service: Annotated[MemoryService, Depends(get_memory_service)],
) -> MemoryImageRead:
    """Associate an existing photograph with a memory of the same patient."""
    image = memory_service.link_photograph_to_memory(
        user=current_user,
        patient_id=patient_id,
        image_id=image_id,
        memory_id=payload.memory_id,
    )
    return MemoryImageRead.model_validate(image, from_attributes=True)
