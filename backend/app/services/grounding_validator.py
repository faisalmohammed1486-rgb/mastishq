"""Phase 09 — Shared Grounding Validator.

Extracted from the Memory Conversation service so every feature that generates
a factual personal-memory response can apply the same guardrails.

Rules
-----
1. An answer that is exactly the INSUFFICIENT_EVIDENCE_MESSAGE is always valid
   (the model correctly admitted it lacked evidence).
2. An answer that contains any of the HALLUCINATION_SIGNALS is flagged.
3. An empty source list is a grounding failure unless the answer is the
   insufficient-evidence acknowledgement.
4. The validator does not re-query the database — it only inspects the already-
   retrieved source memory IDs provided by the caller.
"""

from __future__ import annotations

import re
from uuid import UUID

# Match the exact message defined in conversation_service to avoid duplication
INSUFFICIENT_EVIDENCE_MESSAGE = (
    "I don't have that memory available right now. Perhaps we can ask your family?"
)

# Phrases that suggest the LLM invented information not grounded in evidence
HALLUCINATION_SIGNALS: list[str] = [
    "as far as i know",
    "i believe",
    "i think",
    "probably",
    "i assume",
    "i'm not sure but",
    "i'm not certain but",
    "you might have",
    "you may have",
    "it is possible that",
    "this may be",
    "this could be",
    "i cannot confirm",
    "i cannot verify",
]

# Hard stop: medical content that must never appear in personal-memory answers
MEDICAL_SIGNALS: list[str] = [
    "diagnosis",
    "prescri",
    "medication dosage",
    "treatment plan",
    "clinical",
    "symptom",
    "take this pill",
    "take your medicine",
]


class GroundingValidator:
    """Stateless validator applied to every AI-generated personal-memory answer."""

    def is_grounded(
        self,
        *,
        answer: str,
        source_memory_ids: list[UUID],
        patient_id: UUID,  # noqa: ARG002 — reserved for future per-patient policy
    ) -> bool:
        """Return True if the answer appears properly grounded.

        A properly grounded answer:
        - Is the standard insufficient-evidence acknowledgement, OR
        - Has at least one source memory ID, AND
        - Contains no hallucination signals, AND
        - Contains no medical content signals.
        """
        normalized = answer.strip()

        # Explicitly safe: the model admitted insufficient evidence
        if normalized == INSUFFICIENT_EVIDENCE_MESSAGE:
            return True

        # No sources → not grounded
        if not source_memory_ids:
            return False

        lower = normalized.lower()

        # Hallucination signals
        if any(signal in lower for signal in HALLUCINATION_SIGNALS):
            return False

        # Medical content signals (should have been caught earlier, but belt-and-suspenders)
        return not any(signal in lower for signal in MEDICAL_SIGNALS)

    def contains_medical_content(self, answer: str) -> bool:
        """Return True if the answer appears to contain medical advice."""
        lower = answer.strip().lower()
        return any(signal in lower for signal in MEDICAL_SIGNALS)

    def extract_claim_tokens(self, answer: str) -> set[str]:
        """Return the set of significant words in the answer for downstream analysis."""
        return set(re.findall(r"[a-z]{3,}", answer.lower()))

    def validate_workflow_response(
        self,
        *,
        answer: str,
        source_memory_ids: list[UUID],
        patient_id: UUID,
        feature: str,
    ) -> dict[str, object]:
        """Return a structured grounding report for logging and API responses."""
        grounded = self.is_grounded(
            answer=answer,
            source_memory_ids=source_memory_ids,
            patient_id=patient_id,
        )
        has_medical = self.contains_medical_content(answer)
        is_insufficient = answer.strip() == INSUFFICIENT_EVIDENCE_MESSAGE

        return {
            "grounded": grounded,
            "source_count": len(source_memory_ids),
            "has_medical_content": has_medical,
            "is_insufficient_evidence": is_insufficient,
            "feature": feature,
        }
