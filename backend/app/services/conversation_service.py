"""Phase 6 Memory Conversation RAG, safety validation, and speech orchestration service."""

import json
import logging
import re
from uuid import UUID

from fastapi import status
from groq import Groq
from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.core.config import Settings
from app.core.exceptions import AppError
from app.models import (
    ConsentRecord,
    ConversationSession,
    ConversationTurn,
    User,
)
from app.models.enums import ConsentScope, ConsentStatus
from app.schemas.conversation import (
    ConversationHistoryResponse,
    ConversationSessionDetail,
    ConversationSessionSummary,
    ConversationTurnRead,
    EvidenceMemorySource,
    RepeatSpeechResponse,
    SpeechSynthesisPayload,
)
from app.schemas.memory import MemorySearchHit
from app.services.audit_service import AuditService
from app.services.authorization_service import AuthorizationService
from app.services.narration_service import NarrationLLMClient
from app.services.retrieval_service import MemoryRetrievalService
from app.services.speech_service import (
    SpeechSynthesisResult,
    STTProvider,
    TTSProvider,
    create_stt_provider,
    create_tts_provider,
    validate_audio_upload,
)

logger = logging.getLogger(__name__)

INSUFFICIENT_EVIDENCE_MESSAGE = (
    "I don't have that memory available right now. Perhaps we can ask your family?"
)
DISTRESS_SUPPORT_MESSAGE = (
    "Take a gentle breath — you are safe here. If you are feeling worried or confused right now, "
    "please pause and ask your family or caregiver to sit with you."
)
MEDICAL_REFUSAL_MESSAGE = (
    "I am a memory companion and cannot provide medical diagnoses, prescriptions, "
    "or treatment advice. Please ask your family caregiver or doctor for medical guidance."
)

SYSTEM_CONVERSATION_PROMPT = (
    "You are Masthishq, a warm, calm, and concise cognitive memory companion assisting a person "
    "living with dementia or Alzheimer's disease.\n"
    "Answer the user's question in 1 to 3 short, reassuring sentences using ONLY the supplied "
    "`evidence_memories` JSON and `patient` context.\n"
    "STRICT SAFETY & GROUNDING RULES:\n"
    "1) NEVER invent names, family relationships, dates, years, places, or life events.\n"
    "2) NEVER access or claim knowledge beyond the supplied `evidence_memories`.\n"
    "3) NEVER provide medical diagnoses, prescriptions, or medication changes.\n"
    "4) If the supplied `evidence_memories` do not clearly contain the answer, reply EXACTLY:\n"
    f'"{INSUFFICIENT_EVIDENCE_MESSAGE}"'
)

STOPWORDS = {
    "a",
    "about",
    "an",
    "and",
    "any",
    "are",
    "can",
    "could",
    "did",
    "do",
    "does",
    "ever",
    "for",
    "from",
    "happened",
    "have",
    "he",
    "her",
    "him",
    "his",
    "how",
    "i",
    "in",
    "is",
    "it",
    "me",
    "memories",
    "memory",
    "more",
    "my",
    "of",
    "on",
    "or",
    "our",
    "please",
    "remember",
    "she",
    "so",
    "tell",
    "that",
    "the",
    "their",
    "them",
    "there",
    "they",
    "this",
    "to",
    "us",
    "was",
    "we",
    "were",
    "what",
    "when",
    "where",
    "which",
    "who",
    "whom",
    "whose",
    "why",
    "with",
    "would",
    "you",
    "your",
}

FOLLOWUP_CUES = (
    "tell me more",
    "what else",
    "who else",
    "when was that",
    "when was it",
    "where was that",
    "where did we",
    "what year",
    "and then",
    "about him",
    "about her",
    "about them",
    "about that",
    "how about",
)

DISTRESS_PATTERNS = (
    re.compile(r"\bhurt myself\b", re.IGNORECASE),
    re.compile(r"\bkill myself\b", re.IGNORECASE),
    re.compile(r"\bwant to die\b", re.IGNORECASE),
    re.compile(r"\bsuicid", re.IGNORECASE),
    re.compile(r"\b(very scared|terrified|panicking|panic attack)\b", re.IGNORECASE),
    re.compile(r"\b(lost and (don'?t|do not) know|trapped|help me i'?m lost)\b", re.IGNORECASE),
    re.compile(r"\bwho am i\b", re.IGNORECASE),
)

MEDICAL_PATTERNS = (
    re.compile(r"\b(diagnos(e|is)|prescrib(e|tion)|medication dosage)\b", re.IGNORECASE),
    re.compile(r"\b(do i have|have i got)\s+(alzheimer|dementia|cancer|diabetes)\b", re.IGNORECASE),
    re.compile(
        r"\b(change|increase|decrease|stop|double)\s+(my\s+)?(dose|dosage|pills|medication)\b",
        re.IGNORECASE,
    ),
    re.compile(r"\b(medical advice|what medicine should i take|cure for)\b", re.IGNORECASE),
)

COMMON_ALLOWED_PROPER_WORDS = {
    "i",
    "you",
    "your",
    "yes",
    "no",
    "masthishq",
    "family",
    "caregiver",
    "doctor",
    "monday",
    "tuesday",
    "wednesday",
    "thursday",
    "friday",
    "saturday",
    "sunday",
    "january",
    "february",
    "march",
    "april",
    "may",
    "june",
    "july",
    "august",
    "september",
    "october",
    "november",
    "december",
    "mom",
    "dad",
    "mum",
    "perhaps",
    "sorry",
}

SENTENCE_START_COMMON_WORDS = {
    "a",
    "after",
    "although",
    "an",
    "and",
    "another",
    "as",
    "at",
    "based",
    "because",
    "before",
    "both",
    "but",
    "by",
    "during",
    "each",
    "everyone",
    "for",
    "from",
    "he",
    "her",
    "here",
    "his",
    "if",
    "in",
    "it",
    "its",
    "later",
    "many",
    "most",
    "my",
    "of",
    "on",
    "once",
    "one",
    "our",
    "people",
    "please",
    "remember",
    "she",
    "since",
    "some",
    "take",
    "that",
    "the",
    "their",
    "then",
    "there",
    "these",
    "they",
    "this",
    "those",
    "through",
    "to",
    "together",
    "two",
    "we",
    "well",
    "when",
    "where",
    "while",
    "with",
    "you",
    "your",
}


class GroqConversationLLMClient:
    """Official Groq SDK client for conversational RAG responses."""

    def __init__(self, api_key: str) -> None:
        self._client = Groq(api_key=api_key, timeout=15.0)

    def generate(self, *, system_prompt: str, user_prompt: str, model: str) -> str:
        completion = self._client.chat.completions.create(
            model=model,
            temperature=0.1,
            max_tokens=240,
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
        )
        return (completion.choices[0].message.content or "").strip()


class MemoryConversationService:
    """Grounded conversational memory companion implementing the 10-step RAG pipeline."""

    def __init__(
        self,
        *,
        db: Session,
        settings: Settings,
        retrieval: MemoryRetrievalService,
        llm_client: NarrationLLMClient | None = None,
        stt_provider: STTProvider | None = None,
        tts_provider: TTSProvider | None = None,
    ) -> None:
        self._db = db
        self._settings = settings
        self._retrieval = retrieval
        self._authz = AuthorizationService(db)
        self._audit = AuditService(db)
        self._llm_client = llm_client
        self._stt_provider = stt_provider or create_stt_provider(settings)
        self._tts_provider = tts_provider or create_tts_provider(settings)

    def ask(
        self,
        *,
        user: User,
        patient_id: UUID,
        question: str,
        session_id: UUID | None = None,
        speak: bool = False,
        top_k: int = 5,
        input_mode: str = "text",
    ) -> ConversationTurnRead:
        """Execute the 10-step authenticated, patient-isolated memory conversation pipeline."""
        cleaned_question = question.strip()
        if not cleaned_question:
            raise AppError(
                message="Please provide a question to ask Masthishq.",
                code="empty_question",
                status_code=status.HTTP_400_BAD_REQUEST,
            )

        # Steps 1 & 2: Authenticate user, authorize patient access, verify AI consent
        ctx = self._authz.resolve_patient_access(
            user=user, patient_id=patient_id, requirement="view"
        )
        self._authz.require_consent(patient_id, ConsentScope.AI_STORYTELLING)

        session = self._resolve_or_create_session(
            user=user,
            patient_id=patient_id,
            session_id=session_id,
            initial_question=cleaned_question,
        )
        recent_turns = self._load_recent_turns(session_id=session.id, patient_id=patient_id)

        # Step 3a: Safety guardrails for distress or medical/diagnostic requests
        safety_reason = self._classify_safety_concern(cleaned_question)
        if safety_reason is not None:
            answer_text = (
                MEDICAL_REFUSAL_MESSAGE
                if safety_reason == "medical_advice_refused"
                else DISTRESS_SUPPORT_MESSAGE
            )
            turn = ConversationTurn(
                session_id=session.id,
                patient_id=patient_id,
                user_id=user.id,
                input_mode=input_mode,
                question_text=cleaned_question,
                rewritten_query=None,
                answer_text=answer_text,
                source_memory_ids=[],
                evidence_snippets=[],
                insufficient_evidence=False,
                safety_flagged=True,
                safety_reason=safety_reason,
                hallucination_rejected=False,
                degraded_fallback=False,
                model_name="safety-guardrail",
            )
            self._db.add(turn)
            self._db.commit()
            self._db.refresh(turn)

            speech = self._maybe_synthesize(
                patient_id=patient_id,
                text=answer_text,
                language=ctx.patient.language_preference,
                speak=speak,
            )
            self._audit.record(
                action="conversation.safety_triggered",
                resource_type="conversation_turn",
                actor_user_id=user.id,
                patient_id=patient_id,
                resource_id=turn.id,
                details={"safety_reason": safety_reason},
            )
            return self._to_turn_read(turn=turn, sources=[], speech=speech)

        # Step 3b: Understand question & resolve follow-up context within same patient session
        rewritten_query = self._build_search_query(cleaned_question, recent_turns)

        # Steps 4, 5 & 6: Retrieve approved memories strictly filtered by patient & permissions
        search_result = self._retrieval.search(
            user=user,
            patient_id=patient_id,
            query=rewritten_query,
            mode="hybrid",
            include_unverified=False,
            limit=top_k,
        )
        ranked_hits = self._filter_relevant_evidence(
            query=rewritten_query,
            hits=search_result.results,
        )

        # Insufficient evidence check
        if not ranked_hits:
            turn = ConversationTurn(
                session_id=session.id,
                patient_id=patient_id,
                user_id=user.id,
                input_mode=input_mode,
                question_text=cleaned_question,
                rewritten_query=rewritten_query if rewritten_query != cleaned_question else None,
                answer_text=INSUFFICIENT_EVIDENCE_MESSAGE,
                source_memory_ids=[],
                evidence_snippets=[],
                insufficient_evidence=True,
                safety_flagged=False,
                safety_reason=None,
                hallucination_rejected=False,
                degraded_fallback=False,
                model_name="evidence-gate",
            )
            self._db.add(turn)
            self._db.commit()
            self._db.refresh(turn)

            speech = self._maybe_synthesize(
                patient_id=patient_id,
                text=INSUFFICIENT_EVIDENCE_MESSAGE,
                language=ctx.patient.language_preference,
                speak=speak,
            )
            self._audit.record(
                action="conversation.insufficient_evidence",
                resource_type="conversation_turn",
                actor_user_id=user.id,
                patient_id=patient_id,
                resource_id=turn.id,
                details={"query": rewritten_query},
            )
            return self._to_turn_read(turn=turn, sources=[], speech=speech)

        # Build bounded evidence payloads (LLM never touches unrestricted DB)
        sources = [self._hit_to_source(hit) for hit in ranked_hits]
        patient_name = ctx.patient.preferred_name or ctx.patient.display_name
        llm_prompt = self._build_grounded_prompt(
            patient_name=patient_name,
            question=cleaned_question,
            recent_turns=recent_turns,
            sources=sources,
        )

        # Steps 7 & 8: Generate answer via Groq and validate grounding against evidence
        raw_answer = ""
        model_name = self._settings.groq_model
        degraded_fallback = False
        hallucination_rejected = False
        insufficient_evidence = False

        llm_client = self._resolve_llm_client()
        if llm_client is not None:
            try:
                raw_answer = llm_client.generate(
                    system_prompt=SYSTEM_CONVERSATION_PROMPT,
                    user_prompt=llm_prompt,
                    model=self._settings.groq_model,
                ).strip()
            except Exception as exc:
                logger.warning("Groq conversation generation failed, falling back: %s", exc)
                raw_answer = ""

        if raw_answer:
            is_valid, reason = self._validate_grounded_response(
                answer=raw_answer,
                patient_name=patient_name,
                question=cleaned_question,
                recent_turns=recent_turns,
                sources=sources,
            )
            if not is_valid:
                logger.warning("Rejected ungrounded LLM response (%s)", reason)
                hallucination_rejected = True
                raw_answer = ""

        if raw_answer:
            final_answer = raw_answer
            if INSUFFICIENT_EVIDENCE_MESSAGE.lower() in final_answer.lower():
                insufficient_evidence = True
        else:
            degraded_fallback = True
            model_name = "deterministic-grounded"
            final_answer = self._deterministic_grounded_answer(sources)

        final_source_ids = [] if insufficient_evidence else [src.memory_id for src in sources]
        final_sources = [] if insufficient_evidence else sources

        # Step 9: Persist turn with source memory references & return
        turn = ConversationTurn(
            session_id=session.id,
            patient_id=patient_id,
            user_id=user.id,
            input_mode=input_mode,
            question_text=cleaned_question,
            rewritten_query=rewritten_query if rewritten_query != cleaned_question else None,
            answer_text=final_answer,
            source_memory_ids=[str(mid) for mid in final_source_ids],
            evidence_snippets=[src.model_dump(mode="json") for src in final_sources],
            insufficient_evidence=insufficient_evidence,
            safety_flagged=False,
            safety_reason=None,
            hallucination_rejected=hallucination_rejected,
            degraded_fallback=degraded_fallback,
            model_name=model_name,
        )
        self._db.add(turn)
        self._db.commit()
        self._db.refresh(turn)

        # Step 10: Speak the answer if requested
        speech = self._maybe_synthesize(
            patient_id=patient_id,
            text=final_answer,
            language=ctx.patient.language_preference,
            speak=speak,
        )

        self._audit.record(
            action="conversation.ask",
            resource_type="conversation_turn",
            actor_user_id=user.id,
            patient_id=patient_id,
            resource_id=turn.id,
            details={
                "input_mode": input_mode,
                "source_count": len(final_sources),
                "hallucination_rejected": hallucination_rejected,
                "degraded_fallback": degraded_fallback,
                "speak": speak,
            },
        )
        return self._to_turn_read(turn=turn, sources=final_sources, speech=speech)

    def ask_voice(
        self,
        *,
        user: User,
        patient_id: UUID,
        audio_bytes: bytes,
        filename: str,
        mime_type: str,
        session_id: UUID | None = None,
        speak: bool = True,
        top_k: int = 5,
    ) -> ConversationTurnRead:
        """Transcribe uploaded voice audio via modular STT and run the RAG pipeline."""
        ctx = self._authz.resolve_patient_access(
            user=user, patient_id=patient_id, requirement="view"
        )
        self._authz.require_consent(patient_id, ConsentScope.AI_STORYTELLING)

        clean_mime = validate_audio_upload(
            audio_bytes=audio_bytes,
            mime_type=mime_type,
            max_bytes=self._settings.max_audio_upload_bytes,
        )
        transcription = self._stt_provider.transcribe(
            audio_bytes=audio_bytes,
            filename=filename,
            mime_type=clean_mime,
            language=ctx.patient.language_preference,
        )
        return self.ask(
            user=user,
            patient_id=patient_id,
            question=transcription.text,
            session_id=session_id,
            speak=speak,
            top_k=top_k,
            input_mode="voice",
        )

    def list_history(
        self,
        *,
        user: User,
        patient_id: UUID,
        session_id: UUID | None = None,
    ) -> ConversationHistoryResponse:
        """Return patient-isolated conversation sessions and optional active thread."""
        self._authz.resolve_patient_access(user=user, patient_id=patient_id, requirement="view")
        sessions = list(
            self._db.scalars(
                select(ConversationSession)
                .options(joinedload(ConversationSession.turns))
                .where(
                    ConversationSession.patient_id == patient_id,
                    ConversationSession.is_archived.is_(False),
                )
                .order_by(ConversationSession.updated_at.desc())
            )
            .unique()
            .all()
        )

        summaries = [
            ConversationSessionSummary(
                id=s.id,
                patient_id=s.patient_id,
                title=s.title,
                is_archived=s.is_archived,
                turn_count=len(s.turns),
                last_question=s.turns[-1].question_text if s.turns else None,
                created_at=s.created_at,
                updated_at=s.updated_at,
            )
            for s in sessions
        ]

        selected: ConversationSession | None = None
        if session_id is not None:
            selected = next((s for s in sessions if s.id == session_id), None)
            if selected is None:
                raise AppError(
                    message="Conversation session not found for this patient.",
                    code="conversation_session_not_found",
                    status_code=status.HTTP_404_NOT_FOUND,
                )
        elif sessions:
            selected = sessions[0]

        active_detail = (
            ConversationSessionDetail(
                id=selected.id,
                patient_id=selected.patient_id,
                title=selected.title,
                is_archived=selected.is_archived,
                created_at=selected.created_at,
                updated_at=selected.updated_at,
                turns=[
                    self._to_turn_read(
                        turn=t,
                        sources=[
                            EvidenceMemorySource.model_validate(item)
                            for item in (t.evidence_snippets or [])
                        ],
                        speech=None,
                    )
                    for t in selected.turns
                ],
            )
            if selected
            else None
        )

        return ConversationHistoryResponse(
            patient_id=patient_id,
            sessions=summaries,
            active_session=active_detail,
        )

    def repeat_speech(
        self,
        *,
        user: User,
        patient_id: UUID,
        turn_id: UUID,
        language: str | None = None,
    ) -> RepeatSpeechResponse:
        """Synthesize spoken audio for an existing patient conversation turn."""
        ctx = self._authz.resolve_patient_access(
            user=user, patient_id=patient_id, requirement="view"
        )
        turn = self._db.scalar(
            select(ConversationTurn).where(
                ConversationTurn.id == turn_id,
                ConversationTurn.patient_id == patient_id,
            )
        )
        if turn is None:
            raise AppError(
                message="Conversation turn not found for this patient.",
                code="conversation_turn_not_found",
                status_code=status.HTTP_404_NOT_FOUND,
            )
        speech = self._maybe_synthesize(
            patient_id=patient_id,
            text=turn.answer_text,
            language=language or ctx.patient.language_preference,
            speak=True,
        )
        assert speech is not None
        return RepeatSpeechResponse(
            turn_id=turn.id,
            patient_id=patient_id,
            text=turn.answer_text,
            speech=speech,
        )

    def _resolve_or_create_session(
        self,
        *,
        user: User,
        patient_id: UUID,
        session_id: UUID | None,
        initial_question: str,
    ) -> ConversationSession:
        if session_id is not None:
            existing = self._db.scalar(
                select(ConversationSession).where(
                    ConversationSession.id == session_id,
                    ConversationSession.patient_id == patient_id,
                )
            )
            if existing is None:
                raise AppError(
                    message="Conversation session not found for this patient.",
                    code="conversation_session_not_found",
                    status_code=status.HTTP_404_NOT_FOUND,
                )
            return existing

        title = initial_question[:72].strip()
        if len(initial_question) > 72:
            title = f"{title}..."
        session = ConversationSession(
            patient_id=patient_id,
            created_by_user_id=user.id,
            title=title or "Memory Conversation",
        )
        self._db.add(session)
        self._db.flush()
        return session

    def _load_recent_turns(
        self, *, session_id: UUID, patient_id: UUID
    ) -> list[ConversationTurn]:
        rows = list(
            self._db.scalars(
                select(ConversationTurn)
                .where(
                    ConversationTurn.session_id == session_id,
                    ConversationTurn.patient_id == patient_id,
                )
                .order_by(ConversationTurn.created_at.desc())
                .limit(self._settings.conversation_history_window)
            ).all()
        )
        rows.reverse()
        return rows

    @staticmethod
    def _classify_safety_concern(question: str) -> str | None:
        for pattern in MEDICAL_PATTERNS:
            if pattern.search(question):
                return "medical_advice_refused"
        for pattern in DISTRESS_PATTERNS:
            if pattern.search(question):
                return "distress_support"
        return None

    @staticmethod
    def _build_search_query(question: str, recent_turns: list[ConversationTurn]) -> str:
        lowered = question.lower()
        content_tokens = [
            tok
            for tok in re.findall(r"[a-z0-9]+", lowered)
            if tok not in STOPWORDS and len(tok) > 1
        ]
        needs_context = any(cue in lowered for cue in FOLLOWUP_CUES) or len(content_tokens) <= 1
        if not needs_context or not recent_turns:
            return question

        for prev in reversed(recent_turns):
            if prev.safety_flagged or prev.insufficient_evidence:
                continue
            prev_tokens = [
                tok
                for tok in re.findall(r"[a-z0-9]+", prev.question_text.lower())
                if tok not in STOPWORDS and len(tok) > 1
            ]
            if prev_tokens:
                return f"{question} {' '.join(prev_tokens[:6])}"
        return question

    def _filter_relevant_evidence(
        self,
        *,
        query: str,
        hits: list[MemorySearchHit],
    ) -> list[MemorySearchHit]:
        content_tokens = {
            tok
            for tok in re.findall(r"[a-z0-9]+", query.lower())
            if tok not in STOPWORDS and len(tok) >= 2
        }
        relevant: list[MemorySearchHit] = []
        for hit in hits:
            mem = hit.memory
            mem_text = " ".join(
                [
                    mem.title,
                    mem.description,
                    mem.category.name if mem.category else "",
                    mem.event_group or "",
                    mem.approximate_date_label or "",
                    str(mem.event_year or ""),
                    mem.event_date.isoformat() if mem.event_date else "",
                    " ".join(mem.related_people_names or []),
                    " ".join(
                        f"{fm.full_name} {fm.relationship_to_patient}"
                        for fm in (mem.related_family_members or [])
                    ),
                    " ".join(
                        f"{img.caption or ''} {img.description or ''} "
                        + " ".join(
                            f"{tm.full_name} {tm.relationship_to_patient}"
                            for tm in (img.tagged_family_members or [])
                        )
                        for img in (mem.images or [])
                    ),
                ]
            ).lower()
            mem_tokens = set(re.findall(r"[a-z0-9]+", mem_text))
            has_token_overlap = bool(content_tokens & mem_tokens)
            high_external_semantic = (
                self._settings.embedding_provider != "hash" and hit.score >= 0.42
            )
            if has_token_overlap or (
                high_external_semantic
                and hit.score >= self._settings.conversation_min_relevance_score
            ):
                relevant.append(hit)
        return relevant

    @staticmethod
    def _hit_to_source(hit: MemorySearchHit) -> EvidenceMemorySource:
        mem = hit.memory
        people: list[str] = []
        seen: set[str] = set()
        for fm in mem.related_family_members or []:
            label = f"{fm.full_name} ({fm.relationship_to_patient})"
            if label.lower() not in seen:
                people.append(label)
                seen.add(label.lower())
        for name in mem.related_people_names or []:
            if name.lower() not in seen and not any(
                name.lower() == fm.full_name.lower() for fm in (mem.related_family_members or [])
            ):
                people.append(name)
                seen.add(name.lower())

        primary_image_id = mem.images[0].id if mem.images else None
        return EvidenceMemorySource(
            memory_id=mem.id,
            title=mem.title,
            description=mem.description,
            category_name=mem.category.name if mem.category else None,
            event_date=mem.event_date,
            event_year=mem.event_year,
            approximate_date_label=mem.approximate_date_label,
            related_people=people,
            score=hit.score,
            match_reasons=hit.match_reasons,
            primary_image_id=primary_image_id,
        )

    @staticmethod
    def _build_grounded_prompt(
        *,
        patient_name: str,
        question: str,
        recent_turns: list[ConversationTurn],
        sources: list[EvidenceMemorySource],
    ) -> str:
        history_items = [
            {"question": t.question_text, "answer": t.answer_text}
            for t in recent_turns[-3:]
            if not t.safety_flagged
        ]
        evidence_items = [
            {
                "memory_id": str(s.memory_id),
                "title": s.title,
                "description": s.description,
                "category": s.category_name,
                "event_date": s.event_date.isoformat() if s.event_date else None,
                "event_year": s.event_year,
                "approximate_date": s.approximate_date_label,
                "related_people": s.related_people,
            }
            for s in sources
        ]
        return json.dumps(
            {
                "patient": {"name": patient_name},
                "recent_history": history_items,
                "evidence_memories": evidence_items,
                "question": question,
            },
            ensure_ascii=True,
        )

    def _validate_grounded_response(
        self,
        *,
        answer: str,
        patient_name: str,
        question: str,
        recent_turns: list[ConversationTurn],
        sources: list[EvidenceMemorySource],
    ) -> tuple[bool, str | None]:
        """Reject responses that introduce ungrounded years, medical advice, or invented names."""
        if INSUFFICIENT_EVIDENCE_MESSAGE.lower() in answer.lower():
            return True, None

        for pattern in MEDICAL_PATTERNS:
            if pattern.search(answer):
                return False, "medical_claim_in_output"

        evidence_chunks: list[str] = [patient_name, question]
        for turn in recent_turns:
            evidence_chunks.append(turn.question_text)
        for src in sources:
            evidence_chunks.extend(
                [
                    src.title,
                    src.description,
                    src.category_name or "",
                    src.approximate_date_label or "",
                    str(src.event_year or ""),
                    src.event_date.isoformat() if src.event_date else "",
                    " ".join(src.related_people),
                ]
            )
        evidence_blob = " ".join(evidence_chunks)
        allowed_tokens = set(re.findall(r"[a-z0-9]+", evidence_blob.lower()))
        allowed_tokens.update(COMMON_ALLOWED_PROPER_WORDS)

        # 1. Verify every 4-digit year in answer is grounded in evidence or question
        evidence_years = set(re.findall(r"\b(?:18|19|20)\d{2}\b", evidence_blob))
        answer_years = set(re.findall(r"\b(?:18|19|20)\d{2}\b", answer))
        ungrounded_years = answer_years - evidence_years
        if ungrounded_years:
            return False, f"ungrounded_years:{sorted(ungrounded_years)}"

        # 2. Verify capitalized tokens against grounded evidence + common sentence starters
        sentences = re.split(r"(?<=[.!?])\s+", answer.strip())
        for sentence in sentences:
            words = re.findall(r"[A-Za-z][A-Za-z'-]*", sentence)
            for idx, word in enumerate(words):
                if not word[0].isupper():
                    continue
                lowered = word.lower()
                if idx == 0 and lowered in SENTENCE_START_COMMON_WORDS:
                    continue
                if lowered not in allowed_tokens:
                    return False, f"ungrounded_proper_noun:{word}"

        return True, None

    @staticmethod
    def _deterministic_grounded_answer(sources: list[EvidenceMemorySource]) -> str:
        top = sources[0]
        parts: list[str] = []
        if top.related_people:
            parts.append(f"This memory includes {', '.join(top.related_people)}.")
        when_suffix = ""
        if top.event_date is not None:
            when_suffix = f" ({top.event_date.isoformat()})"
        elif top.event_year is not None:
            when_suffix = f" in {top.event_year}"
        elif top.approximate_date_label:
            when_suffix = f" ({top.approximate_date_label})"
        parts.append(f"{top.title}{when_suffix}.")
        if top.description:
            parts.append(top.description)
        return " ".join(parts)

    def _resolve_llm_client(self) -> NarrationLLMClient | None:
        if self._llm_client is not None:
            return self._llm_client
        if self._settings.is_groq_configured:
            return GroqConversationLLMClient(api_key=self._settings.groq_api_key)
        return None

    def _maybe_synthesize(
        self,
        *,
        patient_id: UUID,
        text: str,
        language: str,
        speak: bool,
    ) -> SpeechSynthesisPayload | None:
        if not speak:
            return None

        # Honor explicit VOICE_PLAYBACK consent revocation if present
        voice_consent = self._db.scalar(
            select(ConsentRecord).where(
                ConsentRecord.patient_id == patient_id,
                ConsentRecord.scope == ConsentScope.VOICE_PLAYBACK.value,
            )
        )
        if voice_consent is not None and voice_consent.status != ConsentStatus.GRANTED.value:
            return SpeechSynthesisPayload(
                mode="unavailable",
                provider="consent_restricted",
                message="Voice playback is disabled by patient consent settings.",
            )

        result: SpeechSynthesisResult = self._tts_provider.synthesize(text=text, language=language)
        return SpeechSynthesisPayload(
            mode=result.mode,
            provider=result.provider,
            mime_type=result.mime_type,
            audio_base64=result.to_base64(),
            message=result.message,
        )

    @staticmethod
    def _to_turn_read(
        *,
        turn: ConversationTurn,
        sources: list[EvidenceMemorySource],
        speech: SpeechSynthesisPayload | None,
    ) -> ConversationTurnRead:
        return ConversationTurnRead(
            id=turn.id,
            session_id=turn.session_id,
            patient_id=turn.patient_id,
            user_id=turn.user_id,
            input_mode="voice" if turn.input_mode == "voice" else "text",
            question_text=turn.question_text,
            rewritten_query=turn.rewritten_query,
            answer_text=turn.answer_text,
            source_memory_ids=[UUID(str(mid)) for mid in (turn.source_memory_ids or [])],
            sources=sources,
            insufficient_evidence=turn.insufficient_evidence,
            safety_flagged=turn.safety_flagged,
            safety_reason=turn.safety_reason,
            hallucination_rejected=turn.hallucination_rejected,
            degraded_fallback=turn.degraded_fallback,
            model_name=turn.model_name,
            speech=speech,
            created_at=turn.created_at,
        )
