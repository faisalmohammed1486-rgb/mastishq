/**
 * Phase 10 — Automated Frontend Component, Page, Form, Navigation & API Tests.
 * Bundled via esbuild and executed with Node's native test runner (`node --test`).
 */

import assert from "node:assert/strict";
import { beforeEach, describe, it } from "node:test";
import React from "react";
import { renderToStaticMarkup } from "react-dom/server";

import { App } from "../src/App";
import { AuthorizedImage } from "../src/components/AuthorizedImage";
import { BackendStatusBadge } from "../src/components/BackendStatusBadge";
import { ModeSwitcher } from "../src/components/ModeSwitcher";
import { AuthProvider } from "../src/context/AuthContext";
import { CaregiverNetworkPage } from "../src/pages/CaregiverNetworkPage";
import { LandingPage } from "../src/pages/LandingPage";
import { LoginPage } from "../src/pages/LoginPage";
import PatientHomePage from "../src/pages/PatientHomePage";
import { RegisterPage } from "../src/pages/RegisterPage";
import { apiFetch, loadStoredTokens, saveStoredTokens } from "../src/services/apiClient";
import { getPatientOrchestratorStatus, invokeFeature } from "../src/services/orchestrator";
import { getNewPersonIntroduction } from "../src/services/people";
import {
  canManagePatientCaregivers,
  canManagePatientConsents,
} from "../src/utils/patientPermissions";
import type { CaregiverRelationship, Patient, User } from "../src/types/api";

// ---------------------------------------------------------------------------
// Minimal browser-API polyfills for SSR / Node environment
// ---------------------------------------------------------------------------

function createMemoryStorage(): Storage {
  const store = new Map<string, string>();
  return {
    get length() {
      return store.size;
    },
    clear() {
      store.clear();
    },
    getItem(key: string) {
      return store.get(key) ?? null;
    },
    key(index: number) {
      return Array.from(store.keys())[index] ?? null;
    },
    removeItem(key: string) {
      store.delete(key);
    },
    setItem(key: string, value: string) {
      store.set(key, value);
    },
  };
}

function setOnlineStatus(online: boolean): void {
  Object.defineProperty(globalThis, "navigator", {
    configurable: true,
    value: { onLine: online },
  });
}

beforeEach(() => {
  Object.defineProperty(globalThis, "localStorage", {
    configurable: true,
    value: createMemoryStorage(),
  });
  setOnlineStatus(true);
});

// ---------------------------------------------------------------------------
// 1. Component tests
// ---------------------------------------------------------------------------

describe("UI Components", () => {
  it("matches consent and caregiver controls to patient access permissions", () => {
    const patient: Patient = {
      id: "patient-1",
      user_id: "patient-user",
      created_by_user_id: "patient-user",
      display_name: "Patient",
      preferred_name: null,
      date_of_birth: null,
      language_preference: "en",
      notes: null,
      created_at: "",
      updated_at: "",
    };
    const caregiver: User = {
      id: "caregiver-user",
      email: "caregiver@example.com",
      full_name: "Caregiver",
      role: "caregiver" as const,
      is_active: true,
      created_at: "",
      updated_at: "",
      caregiver_profile: null,
    };
    const relationship: CaregiverRelationship = {
      id: "relationship-1",
      caregiver_id: "caregiver-1",
      caregiver_user_id: caregiver.id,
      caregiver_name: caregiver.full_name,
      caregiver_email: caregiver.email,
      patient_id: patient.id,
      relationship_label: "Family contributor",
      status: "active" as const,
      permission_level: "contributor" as const,
      can_manage_memories: false,
      can_manage_consents: false,
      created_at: "",
      updated_at: "",
    };

    assert.equal(canManagePatientConsents(caregiver, patient, [relationship]), false);
    assert.equal(
      canManagePatientConsents(caregiver, patient, [
        { ...relationship, can_manage_consents: true },
      ]),
      true,
    );
    assert.equal(canManagePatientCaregivers(caregiver, [relationship]), false);
    assert.equal(
      canManagePatientCaregivers(caregiver, [
        { ...relationship, permission_level: "primary" },
      ]),
      true,
    );
    assert.equal(
      canManagePatientConsents(
        { ...caregiver, id: "patient-user", role: "patient" },
        patient,
        [],
      ),
      true,
    );
    assert.equal(
      canManagePatientConsents(
        { ...caregiver, id: "administrator", role: "administrator" },
        patient,
        [],
      ),
      true,
    );
  });

  it("announces only newly recognized family members", () => {
    const recognized = {
      status: "recognized" as const,
      person: { id: "person-1" },
      introduction: "Hello! This is Rahul, your son.",
    };
    const unknown = {
      status: "unknown" as const,
      person: null,
      introduction: "I do not recognize this person.",
    };

    assert.equal(getNewPersonIntroduction(recognized, null), recognized.introduction);
    assert.equal(getNewPersonIntroduction(recognized, "person-1"), null);
    assert.equal(getNewPersonIntroduction(unknown, null), null);
  });

  it("BackendStatusBadge renders online state with version and phase", () => {
    const html = renderToStaticMarkup(
      React.createElement(BackendStatusBadge, {
        health: {
          status: "ok",
          service: "Masthishq",
          version: "0.1.0",
          environment: "test",
          phase: "phase-10",
          face_recognition_demo_mode: false,
          timestamp: "2026-11-27T00:00:00Z",
        },
        loading: false,
        error: null,
        onRefresh: () => undefined,
      }),
    );
    assert.match(html, /Backend Connected \(Masthishq v0\.1\.0\)/);
    assert.match(html, /Environment: test/);
  });

  it("BackendStatusBadge renders offline state gracefully without blocking UI", () => {
    const html = renderToStaticMarkup(
      React.createElement(BackendStatusBadge, {
        health: null,
        loading: false,
        error: "Unable to reach backend",
        onRefresh: () => undefined,
      }),
    );
    assert.match(html, /Backend Offline/);
    assert.match(html, /Start FastAPI on port 8000/);
  });

  it("ModeSwitcher marks active mode via aria-selected", () => {
    const html = renderToStaticMarkup(
      React.createElement(ModeSwitcher, {
        mode: "caregiver",
        onChange: () => undefined,
      }),
    );
    assert.match(html, /Patient Mode/);
    assert.match(html, /Caregiver Mode/);
    assert.match(html, /aria-selected="true"/);
  });

  it("AuthorizedImage renders accessible placeholder before blob fetch", () => {
    const html = renderToStaticMarkup(
      React.createElement(AuthorizedImage, {
        patientId: "p-1",
        memoryId: "m-1",
        imageId: "i-1",
        alt: "Family holiday photograph",
      }),
    );
    assert.match(html, /aria-label="Family holiday photograph"/);
    assert.match(html, /Loading image/);
  });
});

// ---------------------------------------------------------------------------
// 2. Page & Form Validation tests
// ---------------------------------------------------------------------------

describe("Pages & Form Validation", () => {
  it("does not render a contribution review queue or approval workflow", () => {
    const html = renderToStaticMarkup(
      React.createElement(
        AuthProvider,
        null,
        React.createElement(CaregiverNetworkPage),
      ),
    );
    assert.doesNotMatch(html, /Contribution Review Queues|Submit for Review|Pending Approval/);
    assert.match(html, /Caregiver Contribution Network/);
  });

  it("LoginPage renders accessible required email and password inputs", () => {
    const html = renderToStaticMarkup(
      React.createElement(
        AuthProvider,
        null,
        React.createElement(LoginPage, {
          onSuccess: () => undefined,
          onNavigateRegister: () => undefined,
          onBack: () => undefined,
        }),
      ),
    );
    assert.match(html, /Sign in to Masthishq/);
    assert.match(html, /type="email"/);
    assert.match(html, /type="password"/);
    assert.match(html, /Show password/);
    assert.match(html, /Continue with Google/);
    assert.match(html, /required=""/);
    assert.match(html, /Create an account/);
  });

  it("RegisterPage renders role selection (caregiver/patient), password toggle, Google sign-in, and validation constraints", () => {
    const html = renderToStaticMarkup(
      React.createElement(
        AuthProvider,
        null,
        React.createElement(RegisterPage, {
          onSuccess: () => undefined,
          onNavigateLogin: () => undefined,
          onBack: () => undefined,
        }),
      ),
    );
    assert.match(html, /Create a Masthishq Account/);
    assert.match(html, /caregiver/);
    assert.match(html, /patient/);
    assert.match(html, /Show password/);
    assert.match(html, /Continue with Google/);
    assert.match(html, /minLength="2"/);
  });

  it("PatientHomePage prompts to select a patient when activePatient is null", () => {
    const html = renderToStaticMarkup(
      React.createElement(
        AuthProvider,
        null,
        React.createElement(PatientHomePage, {
          setRoute: () => undefined,
        }),
      ),
    );
    assert.match(html, /No patient selected/);
    assert.match(html, /Select a patient/);
  });

  it("LandingPage exposes authentication entry points when unauthenticated", () => {
    const html = renderToStaticMarkup(
      React.createElement(LandingPage, {
        isAuthenticated: false,
      }),
    );
    assert.match(html, /Masthishq/);
    assert.match(html, /Memory Engine/);
  });
});

// ---------------------------------------------------------------------------
// 3. Navigation & Auth Guard tests
// ---------------------------------------------------------------------------

describe("Navigation & Permission Guard", () => {
  it("App renders public sign-in / register navigation and hides private workspace when unauthenticated", () => {
    const html = renderToStaticMarkup(
      React.createElement(AuthProvider, null, React.createElement(App)),
    );
    assert.match(html, /Sign In/);
    assert.match(html, /Register/);
    assert.match(html, /<h1 class="text-lg font-bold tracking-tight text-slate-900">Masthishq<\/h1>/);
    assert.doesNotMatch(html, /Permissions/);
    assert.doesNotMatch(html, /Active Patient:/);
  });
});

// ---------------------------------------------------------------------------
// 4. API Client Integration, Auth Refresh, Timeout & Offline Tests
// ---------------------------------------------------------------------------

describe("API Client & Orchestrator Integration", () => {
  it("apiFetch attaches Bearer token and parses JSON responses", async () => {
    saveStoredTokens({
      access_token: "token-abc",
      refresh_token: "refresh-xyz",
      token_type: "bearer",
      expires_in: 1800,
    });

    let capturedAuth: string | null = null;
    let capturedUrl = "";
    globalThis.fetch = (async (input: RequestInfo | URL, init?: RequestInit) => {
      capturedUrl = String(input);
      const headers = new Headers(init?.headers);
      capturedAuth = headers.get("Authorization");
      return new Response(
        JSON.stringify({
          patient_id: "p-1",
          consents: { memory_storage: true },
          feature_availability: { memory_lane: true },
        }),
        { status: 200, headers: { "Content-Type": "application/json" } },
      );
    }) as typeof fetch;

    const status = await getPatientOrchestratorStatus("p-1");
    assert.equal(capturedUrl, "http://localhost:8000/api/v1/patients/p-1/orchestrator/status");
    assert.equal(capturedAuth, "Bearer token-abc");
    assert.equal(status.feature_availability.memory_lane, true);
  });

  it("invokeFeature sends POST payload to /orchestrator/invoke", async () => {
    saveStoredTokens({
      access_token: "token-abc",
      refresh_token: "refresh-xyz",
      token_type: "bearer",
      expires_in: 1800,
    });

    let capturedMethod = "";
    let capturedBody = "";
    globalThis.fetch = (async (_input: RequestInfo | URL, init?: RequestInit) => {
      capturedMethod = init?.method ?? "";
      capturedBody = String(init?.body ?? "");
      return new Response(
        JSON.stringify({
          authorized: true,
          request_id: "req-1",
          feature: "memory_conversation",
          patient_id: "p-1",
          consents_granted: ["memory_storage", "ai_storytelling"],
          consents_missing: [],
        }),
        { status: 200, headers: { "Content-Type": "application/json" } },
      );
    }) as typeof fetch;

    const res = await invokeFeature("p-1", "memory_conversation", "voice", { q: "Mysore" });
    assert.equal(capturedMethod, "POST");
    assert.match(capturedBody, /"feature":"memory_conversation"/);
    assert.match(capturedBody, /"source":"voice"/);
    assert.equal(res.authorized, true);
  });

  it("apiFetch surfaces backend error envelope messages on 403/422", async () => {
    globalThis.fetch = (async () =>
      new Response(
        JSON.stringify({
          error: {
            code: "consent_required",
            message: "Active patient consent for 'face_recognition' is required.",
          },
        }),
        { status: 403, headers: { "Content-Type": "application/json" } },
      )) as typeof fetch;

    await assert.rejects(
      () => apiFetch("/patients/p-1/people/recognize", { method: "POST" }),
      /Active patient consent for 'face_recognition' is required\./,
    );
  });

  it("apiFetch distinguishes network failures from HTTP credential errors", async () => {
    globalThis.fetch = (async () => {
      throw new TypeError("Failed to fetch");
    }) as typeof fetch;

    await assert.rejects(
      () => apiFetch("/auth/login", { method: "POST", auth: false }),
      /Cannot reach the Masthishq server/i,
    );

    globalThis.fetch = (async () =>
      new Response(
        JSON.stringify({
          error: {
            code: "invalid_credentials",
            message: "Invalid email or password.",
          },
        }),
        { status: 401, headers: { "Content-Type": "application/json" } },
      )) as typeof fetch;

    await assert.rejects(
      () => apiFetch("/auth/login", { method: "POST", auth: false }),
      /Invalid email or password\./,
    );
  });

  it("apiFetch refreshes expired access tokens on 401 and retries", async () => {
    saveStoredTokens({
      access_token: "expired-token",
      refresh_token: "valid-refresh",
      token_type: "bearer",
      expires_in: 1800,
    });

    let callCount = 0;
    globalThis.fetch = (async (input: RequestInfo | URL, init?: RequestInit) => {
      callCount += 1;
      const url = String(input);
      if (url.endsWith("/auth/refresh")) {
        return new Response(
          JSON.stringify({
            access_token: "fresh-token",
            refresh_token: "fresh-refresh",
            token_type: "bearer",
            expires_in: 1800,
          }),
          { status: 200, headers: { "Content-Type": "application/json" } },
        );
      }
      const auth = new Headers(init?.headers).get("Authorization");
      if (auth === "Bearer expired-token") {
        return new Response(JSON.stringify({ error: { message: "Expired" } }), { status: 401 });
      }
      return new Response(JSON.stringify({ ok: true }), { status: 200 });
    }) as typeof fetch;

    const data = await apiFetch<{ ok: boolean }>("/patients");
    assert.equal(data.ok, true);
    assert.equal(callCount, 3);
    assert.equal(loadStoredTokens()?.access_token, "fresh-token");
  });

  it("apiFetch detects offline browser state immediately", async () => {
    setOnlineStatus(false);
    await assert.rejects(() => apiFetch("/health"), /appear to be offline/i);
  });

  it("apiFetch enforces request timeouts via AbortController", async () => {
    globalThis.fetch = ((_input: RequestInfo | URL, init?: RequestInit) =>
      new Promise<Response>((_resolve, reject) => {
        init?.signal?.addEventListener("abort", () => {
          const err = new Error("Aborted");
          err.name = "AbortError";
          reject(err);
        });
      })) as typeof fetch;

    await assert.rejects(
      () => apiFetch("/health", { auth: false, timeoutMs: 25 }),
      /Request timed out/i,
    );
  });
});
