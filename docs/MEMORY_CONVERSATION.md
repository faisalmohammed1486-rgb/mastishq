# Masthishq Memory Conversation Engine

## 1. Architecture & 10-Step RAG Pipeline

Implemented in `backend/app/services/conversation_service.py` (`MemoryConversationService`), exposed under `/api/v1/patients/{patient_id}/conversations`:

1. **Authenticate user:** `get_current_user` validates JWT access tokens.
2. **Identify active patient & consent:** `AuthorizationService.resolve_patient_access(..., requirement="view")` + `ConsentScope.AI_STORYTELLING` (and `ConsentScope.VOICE_PLAYBACK` gate for TTS).
3. **Safety classification & question understanding:** Detects distressing language or requests for medical diagnosis/treatment, and resolves short follow-up questions using recent turns strictly within the same `patient_id` and `ConversationSession`.
4. **Retrieve approved memories:** Queries `MemoryRetrievalService.search(..., mode="hybrid", include_unverified=False)` over PostgreSQL + Qdrant.
5. **Filter by patient & permissions:** Only caregiver-verified, consented memories for `patient_id` are eligible; the LLM never accesses unrestricted database records.
6. **Rank & verify evidence:** Filters hits against substantive query overlap / threshold; if insufficient evidence exists, returns verbatim: `"I don't have that memory available right now. Perhaps we can ask your family?"`.
7. **Grounded Groq generation:** Prompts Groq with structured `evidence_memories` JSON and strict zero-fabrication rules.
8. **Post-generation validation:** `_validate_grounded_response` rejects invented years, medical claims, or ungrounded proper nouns, replacing rejected output with a deterministic evidence-only summary (`hallucination_rejected=True`).
9. **Return source references:** Persists `ConversationTurn` and returns `source_memory_ids` + structured `sources` cards.
10. **Optional voice playback:** Synthesizes speech via modular `TTSProvider` (`POST .../ask`, `POST .../voice`, or `POST .../turns/{turn_id}/speak`).

---

## 2. Modular Speech Providers

Defined in `backend/app/services/speech_service.py`:
- **STT (`STTProvider`):** `GroqWhisperSTTProvider` (`whisper-large-v3-turbo`), `UnavailableSTTProvider`, or injected test/custom providers; validates MIME types and payload size (`MAX_AUDIO_UPLOAD_BYTES`).
- **TTS (`TTSProvider`):** `BrowserFallbackTTSProvider` (signals client Web Speech API), `MacOSLocalSayTTSProvider` (offline AIFF audio bytes when `TTS_PROVIDER=local_say`), `UnavailableTTSProvider`, or injected custom providers.
