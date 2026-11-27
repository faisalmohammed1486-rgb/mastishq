import { apiFetch } from "./apiClient";
import type {
  ConversationHistoryResponse,
  ConversationTurn,
  RepeatSpeechResponse,
} from "../types/api";

export async function fetchConversationHistory(
  patientId: string,
  sessionId?: string,
): Promise<ConversationHistoryResponse> {
  const qs = sessionId ? `?session_id=${encodeURIComponent(sessionId)}` : "";
  return apiFetch<ConversationHistoryResponse>(
    `/patients/${patientId}/conversations${qs}`,
  );
}

export async function askMemoryQuestion(
  patientId: string,
  payload: {
    question: string;
    session_id?: string | null;
    speak?: boolean;
    top_k?: number;
  },
): Promise<ConversationTurn> {
  return apiFetch<ConversationTurn>(`/patients/${patientId}/conversations/ask`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export async function askMemoryVoice(
  patientId: string,
  payload: {
    audioBlob: Blob;
    filename?: string;
    sessionId?: string | null;
    speak?: boolean;
  },
): Promise<ConversationTurn> {
  const form = new FormData();
  form.append("audio", payload.audioBlob, payload.filename || "voice.webm");
  if (payload.sessionId) {
    form.append("session_id", payload.sessionId);
  }
  form.append("speak", payload.speak === false ? "false" : "true");

  return apiFetch<ConversationTurn>(`/patients/${patientId}/conversations/voice`, {
    method: "POST",
    body: form,
  });
}

export async function repeatTurnSpeech(
  patientId: string,
  turnId: string,
): Promise<RepeatSpeechResponse> {
  return apiFetch<RepeatSpeechResponse>(
    `/patients/${patientId}/conversations/turns/${turnId}/speak`,
    {
      method: "POST",
      body: JSON.stringify({}),
    },
  );
}
