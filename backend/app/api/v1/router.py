"""Version 1 API router aggregation."""

from fastapi import APIRouter

from app.api.v1.endpoints.auth import router as auth_router
from app.api.v1.endpoints.awareness import router as awareness_router
from app.api.v1.endpoints.companion import router as companion_router
from app.api.v1.endpoints.contributions import router as contributions_router
from app.api.v1.endpoints.conversation import router as conversation_router
from app.api.v1.endpoints.health import router as health_router
from app.api.v1.endpoints.memories import router as memories_router
from app.api.v1.endpoints.orchestrator import router as orchestrator_router
from app.api.v1.endpoints.patients import router as patients_router
from app.api.v1.endpoints.people import router as people_router
from app.api.v1.endpoints.voice_messages import router as voice_messages_router

api_v1_router = APIRouter()
api_v1_router.include_router(health_router)
api_v1_router.include_router(auth_router)
api_v1_router.include_router(patients_router)
api_v1_router.include_router(memories_router)
api_v1_router.include_router(people_router)
api_v1_router.include_router(awareness_router)
api_v1_router.include_router(companion_router)
api_v1_router.include_router(conversation_router)
api_v1_router.include_router(contributions_router)
api_v1_router.include_router(voice_messages_router)
api_v1_router.include_router(orchestrator_router)
