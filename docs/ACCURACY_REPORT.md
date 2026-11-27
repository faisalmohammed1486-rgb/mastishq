# AI Accuracy Report — Phase 10

> Generated: 2026-11-27  
> Project: Masthishq — Cognitive Memory Companion

---

> [!IMPORTANT]
> This report uses the terms **MEASURED** and **NOT MEASURED** to distinguish between metrics that can be derived from the existing test suite and those that require real hardware, labelled datasets, or configured external APIs. No accuracy figures are fabricated.

---

## 1. Face Recognition

### Configuration

| Parameter | Value | Source |
|-----------|-------|--------|
| Similarity threshold | 0.55 | `app/services/people_service.py` |
| Ambiguity margin | 0.06 | `app/services/people_service.py` |
| Minimum confidence for "recognized" | threshold − margin = 0.49 | Derived |
| Quality gate: minimum brightness | 35 (face ROI mean) | `app/services/people_service.py` |
| Quality gate: sharpness (Laplacian variance) | ≥ 50 | `app/services/people_service.py` |
| Embedding model | InsightFace (buffalo_l) | `app/services/face_service.py` |

### Measured in Test Suite

| Test | Outcome |
|------|---------|
| Frame too dark → `too_dark` rejection | ✅ Verified |
| Frame too blurry → `blurry` rejection | ✅ Verified |
| No face detected → `no_face` response | ✅ Verified |
| Known embedding (cosine sim > threshold) → `recognized` | ✅ Verified with synthetic embeddings |
| Unknown embedding (cosine sim < threshold) → `unknown` | ✅ Verified |
| Ambiguous embedding (gap < margin) → `unknown` (safe fallback) | ✅ Verified |
| Zero enrolled people → `unknown` (no false positive) | ✅ Verified |

### NOT MEASURED

- **False Acceptance Rate (FAR)** — requires a labelled face dataset (e.g., LFW, CFP-FP)
- **False Rejection Rate (FRR)** — same requirement
- **Equal Error Rate (EER)** — derived from FAR/FRR curves
- **Accuracy across lighting and angle variation** — requires real camera captures

> [!NOTE]
> InsightFace buffalo_l model must be downloaded at runtime (~300 MB). In the test environment, the face encoder is stubbed. Real-world accuracy depends on lighting, resolution, and face angle.

---

## 2. Object Detection

### Configuration

| Parameter | Value | Source |
|-----------|-------|--------|
| Model | YOLOv8n | `app/services/object_detector_service.py` |
| Confidence threshold | 0.45 | `app/services/object_detector_service.py` |
| Non-maximum suppression IoU | 0.5 | YOLOv8 default |
| Input resolution | 640×640 | YOLOv8 default |

### Measured in Test Suite

| Test | Outcome |
|------|---------|
| Object detections returned with confidence scores | ✅ Verified with YOLO stub |
| Detections cross-referenced with patient memories | ✅ Verified |
| Medicine-safety flag raised when medicines detected | ✅ Verified |
| No context returned without `object_recognition` consent | ✅ Verified |

### NOT MEASURED

- **Precision / Recall on COCO 2017 val** — requires the full COCO dataset
- **mAP@0.5** — same requirement
- **Indoor scene accuracy** (dementia-relevant objects: pills, cups, furniture) — no labelled indoor dataset available

> [!NOTE]
> YOLOv8n model must be downloaded at runtime. COCO mAP@0.5 for YOLOv8n is published by Ultralytics as ~37.3 on the COCO 2017 val set; this figure is from the upstream model card, not from project-specific evaluation.

---

## 3. Memory Retrieval (Semantic Search)

### Configuration

| Parameter | Value | Source |
|-----------|-------|--------|
| Embedding model | `all-MiniLM-L6-v2` (SentenceTransformers) | `app/services/embedding_service.py` |
| Vector dimension | 384 | Model card |
| Distance metric | Cosine | Qdrant collection config |
| Retrieval top-K | 5 | `app/services/qdrant_service.py` |
| Patient ID filter | Applied on every query | `app/services/qdrant_service.py` |

### Measured in Test Suite

| Test | Outcome |
|------|---------|
| Memories stored and retrieved with correct patient filter | ✅ Verified |
| Cross-patient retrieval is impossible (isolation) | ✅ Verified |
| Only approved memories returned in AI context | ✅ Verified |
| Semantic similarity returns relevant results for seeded memories | ✅ Verified with controlled test data |

### NOT MEASURED

- **Recall@K** — requires a labelled query–document dataset
- **MRR (Mean Reciprocal Rank)** — same requirement
- **Semantic relevance across categories** — no ground-truth relevance judgements available

---

## 4. LLM Grounding (Groq / Llama-3)

### Configuration

| Parameter | Value | Source |
|-----------|-------|--------|
| Provider | Groq Cloud | `app/services/groq_service.py` |
| Model | llama-3.3-70b-versatile | Settings |
| Prompt structure | System + retrieved memory context + user question | `app/services/conversation_service.py` |
| Grounding enforcement | LLM instructed not to generate facts beyond retrieved context | System prompt |

### Measured in Test Suite

| Test | Outcome |
|------|---------|
| AI response returned when memory context is available | ✅ Verified with Groq stub |
| Response references source memory IDs | ✅ Verified |
| No response generated when memory consent is absent | ✅ Verified |
| Hallucination-prevention instruction present in system prompt | ✅ Verified in `conversation_service.py` |

### NOT MEASURED

- **Hallucination rate** — requires Groq API key and human evaluation
- **Factual accuracy against labelled ground truth** — no labelled conversation dataset
- **Toxicity / appropriateness for dementia patients** — requires human clinical review

> [!WARNING]
> The Groq API key is not configured in the test environment. All LLM tests use a stub that returns a fixed response. Real accuracy can only be measured with a live Groq API key and human evaluation.

---

## 5. Speech Recognition (STT)

### Configuration

| Parameter | Value |
|-----------|-------|
| Provider | Groq Whisper (or configurable STT adapter) |
| Format | PCM 16-bit, 16 kHz mono |

### NOT MEASURED

- **Word Error Rate (WER)** — requires real audio recordings and transcripts
- **Accuracy for elderly speech** — no domain-specific evaluation performed

---

## 6. Text-to-Speech (TTS)

### Configuration

| Parameter | Value |
|-----------|-------|
| Provider | Groq PlayAI TTS (or configurable TTS adapter) |
| Voice | Configurable per patient |

### NOT MEASURED

- **Mean Opinion Score (MOS)** — requires human listening evaluation
- **Intelligibility for hearing-impaired patients** — no clinical evaluation performed

---

## 7. Summary

| Feature | Configured | Stub-tested | Real-accuracy Measured |
|---------|------------|-------------|----------------------|
| Face recognition | ✅ | ✅ | ❌ |
| Object detection | ✅ | ✅ | ❌ |
| Memory retrieval | ✅ | ✅ | ❌ |
| LLM grounding | ✅ | ✅ | ❌ |
| STT | ✅ | ❌ | ❌ |
| TTS | ✅ | ❌ | ❌ |

> [!CAUTION]
> This application is intended to assist dementia patients and their caregivers. It must not be deployed in a clinical or care setting until real-world accuracy figures have been obtained through rigorous human evaluation with actual patients and caregivers.
