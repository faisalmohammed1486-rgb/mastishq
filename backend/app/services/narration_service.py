"""Grounded AI memory narration service using Groq with deterministic fallback."""

import json
import logging
from typing import Protocol
from uuid import UUID

from fastapi import status
from groq import Groq
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.exceptions import AppError
from app.models import Memory, User
from app.models.enums import (
    ConsentScope,
    ConsentStatus,
    ContributionStage,
    VerificationStatus,
)
from app.schemas.memory import MemoryNarrationResponse, NarrationFact
from app.services.audit_service import AuditService
from app.services.authorization_service import AuthorizationService
from app.services.memory_service import MemoryService

logger = logging.getLogger(__name__)


class NarrationLLMClient(Protocol):
    """Protocol for LLM text generation backends used by memory narration."""

    def generate(self, *, system_prompt: str, user_prompt: str, model: str) -> str:
        """Return generated text from a system and user prompt."""
        ...


class GroqNarrationClient:
    """Official Groq SDK wrapper for low-latency memory narration."""

    def __init__(self, api_key: str) -> None:
        self._client = Groq(api_key=api_key, timeout=12.0)

    def generate(self, *, system_prompt: str, user_prompt: str, model: str) -> str:
        completion = self._client.chat.completions.create(
            model=model,
            temperature=0.2,
            max_tokens=180,
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
        )
        content = completion.choices[0].message.content or ""
        return content.strip()


SYSTEM_NARRATION_PROMPT = (
    "You are Masthishq, a calm and warm cognitive memory companion for someone living with "
    "dementia. Write a short, reassuring narrative (2 to 3 sentences) in second person ('you') "
    "using ONLY the JSON facts supplied below. "
    "STRICT RULES: "
    "1) Do NOT invent names, relationships, locations, dates, sensory details, or events. "
    "2) Do NOT offer medical advice or diagnoses. "
    "3) If a date or detail is marked unknown, do not guess it."
)


class MemoryNarrationService:
    """Generates strictly fact-grounded narratives from approved patient memories."""

    def __init__(
        self,
        *,
        db: Session,
        settings: Settings,
        memory_service: MemoryService,
        llm_client: NarrationLLMClient | None = None,
    ) -> None:
        self._db = db
        self._settings = settings
        self._memory_service = memory_service
        self._authz = AuthorizationService(db)
        self._audit = AuditService(db)
        self._llm_client = llm_client

    def narrate_memory(
        self,
        *,
        user: User,
        patient_id: UUID,
        memory_id: UUID,
    ) -> MemoryNarrationResponse:
        """Generate a short narrative grounded strictly in an approved memory record."""
        ctx = self._authz.resolve_patient_access(
            user=user, patient_id=patient_id, requirement="view"
        )
        self._authz.require_consent(patient_id, ConsentScope.AI_STORYTELLING)

        memory = self._memory_service.get_memory(
            user=user, patient_id=patient_id, memory_id=memory_id
        )
        if (
            memory.verification_status != VerificationStatus.VERIFIED.value
            or memory.workflow_stage != ContributionStage.APPROVED.value
            or memory.consent_status != ConsentStatus.GRANTED.value
        ):
            raise AppError(
                message="Only caregiver-verified, consented memories can be narrated.",
                code="memory_not_approved_for_narration",
                status_code=status.HTTP_403_FORBIDDEN,
            )

        patient_label = ctx.patient.preferred_name or ctx.patient.display_name
        facts = self._extract_facts(patient_name=patient_label, memory=memory)
        user_prompt = json.dumps(
            {
                "patient_name": ctx.patient.preferred_name or ctx.patient.display_name,
                "facts": [{"label": f.label, "value": f.value} for f in facts],
            },
            ensure_ascii=True,
        )

        narration_text = ""
        degraded = False
        model_name = self._settings.groq_model

        client = self._resolve_llm_client()
        if client is not None:
            try:
                narration_text = client.generate(
                    system_prompt=SYSTEM_NARRATION_PROMPT,
                    user_prompt=user_prompt,
                    model=self._settings.groq_model,
                )
            except Exception as exc:
                logger.warning("Groq narration failed, using deterministic fallback: %s", exc)
                narration_text = ""

        if not narration_text:
            degraded = True
            model_name = "deterministic-fallback"
            narration_text = self._deterministic_fallback(memory)

        self._audit.record(
            action="memory.narrate",
            resource_type="memory",
            actor_user_id=user.id,
            patient_id=patient_id,
            resource_id=memory.id,
            details={"model": model_name, "degraded_fallback": degraded},
        )

        return MemoryNarrationResponse(
            patient_id=patient_id,
            source_memory_ids=[memory.id],
            narration=narration_text,
            model_name=model_name,
            degraded_fallback=degraded,
            supplied_facts=facts,
        )

    def _resolve_llm_client(self) -> NarrationLLMClient | None:
        if self._llm_client is not None:
            return self._llm_client
        if self._settings.is_groq_configured:
            return GroqNarrationClient(api_key=self._settings.groq_api_key)
        return None

    @staticmethod
    def _extract_facts(*, patient_name: str, memory: Memory) -> list[NarrationFact]:
        facts: list[NarrationFact] = [
            NarrationFact(label="Patient", value=patient_name),
            NarrationFact(label="Event", value=memory.title),
            NarrationFact(label="Details", value=memory.description),
        ]
        if memory.category:
            facts.append(NarrationFact(label="Category", value=memory.category.name))
        if memory.event_group:
            facts.append(NarrationFact(label="Event Group", value=memory.event_group))

        if memory.event_date is not None:
            facts.append(NarrationFact(label="Date", value=memory.event_date.isoformat()))
            facts.append(NarrationFact(label="Year", value=str(memory.event_date.year)))
        elif memory.event_year is not None:
            facts.append(NarrationFact(label="Year", value=str(memory.event_year)))
        elif memory.approximate_date_label:
            facts.append(
                NarrationFact(label="Approximate Time", value=memory.approximate_date_label)
            )

        for member in memory.related_family_members:
            facts.append(
                NarrationFact(
                    label="Person",
                    value=f"{member.full_name} ({member.relationship_to_patient})",
                )
            )

        linked_names = {m.full_name.lower() for m in memory.related_family_members}
        for name in memory.related_people_names or []:
            if name.lower() not in linked_names:
                facts.append(NarrationFact(label="Person", value=name))

        for img in memory.images:
            if img.caption:
                facts.append(NarrationFact(label="Photo Caption", value=img.caption))

        return facts

    @staticmethod
    def _deterministic_fallback(memory: Memory) -> str:
        sentences: list[str] = []
        if memory.related_family_members:
            rel_parts = [
                f"{m.full_name} is your {m.relationship_to_patient.lower()}"
                for m in memory.related_family_members
            ]
            sentences.append(f"{', and '.join(rel_parts)}.")
        elif memory.related_people_names:
            sentences.append(
                f"This memory includes {', '.join(memory.related_people_names)}."
            )

        when_suffix = ""
        if memory.event_date is not None:
            when_suffix = f" ({memory.event_date.isoformat()})"
        elif memory.event_year is not None:
            when_suffix = f" in {memory.event_year}"
        elif memory.approximate_date_label:
            when_suffix = f" ({memory.approximate_date_label})"

        sentences.append(f"{memory.title}{when_suffix}.")
        if memory.description:
            sentences.append(memory.description)
        return " ".join(sentences)
