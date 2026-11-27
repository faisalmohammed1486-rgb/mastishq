"""Memory Conversation RAG and Voice endpoints."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, File, Form, Query, UploadFile, status

from app.api.deps import get_conversation_service, get_current_user
from app.models import User
from app.schemas.conversation import (
    ConversationAskRequest,
    ConversationHistoryResponse,
    ConversationTurnRead,
    RepeatSpeechRequest,
    RepeatSpeechResponse,
)
from app.services.conversation_service import MemoryConversationService

router = APIRouter(
    prefix="/patients/{patient_id}/conversations",
    tags=["Memory Conversation"],
)


@router.get(
    "",
    response_model=ConversationHistoryResponse,
    summary="List conversation sessions and turn history for a patient",
)
def get_conversation_history(
    patient_id: UUID,
    current_user: Annotated[User, Depends(get_current_user)],
    conversation_service: Annotated[
        MemoryConversationService, Depends(get_conversation_service)
    ],
    session_id: Annotated[UUID | None, Query()] = None,
) -> ConversationHistoryResponse:
    """Return patient-isolated conversation sessions and selected session turns."""
    return conversation_service.list_history(
        user=current_user,
        patient_id=patient_id,
        session_id=session_id,
    )


@router.post(
    "/ask",
    response_model=ConversationTurnRead,
    status_code=status.HTTP_201_CREATED,
    summary="Ask Masthishq a memory question in text mode",
)
def ask_memory_question(
    patient_id: UUID,
    payload: ConversationAskRequest,
    current_user: Annotated[User, Depends(get_current_user)],
    conversation_service: Annotated[
        MemoryConversationService, Depends(get_conversation_service)
    ],
) -> ConversationTurnRead:
    """Run the 10-step grounded RAG pipeline for a text question."""
    return conversation_service.ask(
        user=current_user,
        patient_id=patient_id,
        question=payload.question,
        session_id=payload.session_id,
        speak=payload.speak,
        top_k=payload.top_k,
        input_mode="text",
    )


@router.post(
    "/voice",
    response_model=ConversationTurnRead,
    status_code=status.HTTP_201_CREATED,
    summary="Ask Masthishq via voice audio upload (STT -> RAG -> optional TTS)",
)
async def ask_memory_voice(
    patient_id: UUID,
    current_user: Annotated[User, Depends(get_current_user)],
    conversation_service: Annotated[
        MemoryConversationService, Depends(get_conversation_service)
    ],
    audio: Annotated[UploadFile, File(...)],
    session_id: Annotated[UUID | None, Form()] = None,
    speak: Annotated[bool, Form()] = True,
    top_k: Annotated[int, Form()] = 5,
) -> ConversationTurnRead:
    """Transcribe voice input with modular STT, answer via RAG, and return optional TTS."""
    audio_bytes = await audio.read()
    return conversation_service.ask_voice(
        user=current_user,
        patient_id=patient_id,
        audio_bytes=audio_bytes,
        filename=audio.filename or "voice.webm",
        mime_type=audio.content_type or "audio/webm",
        session_id=session_id,
        speak=speak,
        top_k=max(1, min(10, top_k)),
    )


@router.post(
    "/turns/{turn_id}/speak",
    response_model=RepeatSpeechResponse,
    summary="Repeat spoken playback for an existing conversation turn",
)
def repeat_turn_speech(
    patient_id: UUID,
    turn_id: UUID,
    current_user: Annotated[User, Depends(get_current_user)],
    conversation_service: Annotated[
        MemoryConversationService, Depends(get_conversation_service)
    ],
    payload: RepeatSpeechRequest | None = None,
) -> RepeatSpeechResponse:
    """Generate spoken playback payload for repeating a previous assistant answer."""
    return conversation_service.repeat_speech(
        user=current_user,
        patient_id=patient_id,
        turn_id=turn_id,
        language=payload.language if payload else None,
    )
