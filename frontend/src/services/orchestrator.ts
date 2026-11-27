/**
 * Phase 09 — Central AI Orchestrator frontend service.
 *
 * Thin client for the two orchestrator endpoints:
 *   GET  /patients/{id}/orchestrator/status
 *   POST /patients/{id}/orchestrator/invoke
 *
 * All calls are routed through the shared `apiFetch` helper so JWT auth
 * and error handling are consistent with every other service.
 */

import { apiFetch } from "./apiClient";

// ---------------------------------------------------------------------------
// Types — mirrors orchestrator Pydantic schemas
// ---------------------------------------------------------------------------

/** All recognised feature identifiers. */
export type FeatureId =
  | "memory_lane"
  | "face_recognition"
  | "environmental_awareness"
  | "daily_companion"
  | "memory_conversation"
  | "caregiver_contribution"
  | "familiar_voice"
  | "memory_narration";

/** Unified consent + feature availability snapshot for the patient dashboard. */
export interface FeatureAvailabilityResponse {
  patient_id: string;
  /** Map of ConsentScope value → granted flag. */
  consents: Record<string, boolean>;
  /** Map of FeatureId value → available flag (all required consents granted). */
  feature_availability: Record<string, boolean>;
}

/** Authorization result returned by the orchestrator invoke endpoint. */
export interface WorkflowInvokeResponse {
  authorized: boolean;
  request_id: string;
  feature: string;
  patient_id: string;
  consents_granted: string[];
  consents_missing: string[];
}

// ---------------------------------------------------------------------------
// API helpers
// ---------------------------------------------------------------------------

const base = (patientId: string) =>
  `/patients/${patientId}/orchestrator`;

/**
 * Fetch the unified feature-availability and consent snapshot for a patient.
 * Used by the Patient Home Dashboard on mount.
 */
export function getPatientOrchestratorStatus(
  patientId: string,
): Promise<FeatureAvailabilityResponse> {
  return apiFetch<FeatureAvailabilityResponse>(`${base(patientId)}/status`, {
    method: "GET",
  });
}

/**
 * Authorize a feature invocation through the central orchestrator.
 *
 * Returns the authorization context (request_id, consents) that downstream
 * feature handlers can use for correlation and audit.
 *
 * Does NOT execute the feature — each feature has its own endpoint.
 */
export function invokeFeature(
  patientId: string,
  feature: FeatureId,
  source: "web" | "api" | "voice" = "web",
  payload: Record<string, unknown> = {},
): Promise<WorkflowInvokeResponse> {
  return apiFetch<WorkflowInvokeResponse>(`${base(patientId)}/invoke`, {
    method: "POST",
    body: JSON.stringify({ feature, source, payload }),
  });
}
