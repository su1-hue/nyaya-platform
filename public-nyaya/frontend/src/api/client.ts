/**
 * Typed API client for the Phase 1 backend (arch §21).
 *
 * Cookie-based auth: the `nl_session` cookie is HttpOnly, so the browser
 * manages it — every request is same-origin with `credentials: "include"`.
 * Responses use the `{data, meta, error}` envelope; `request` unwraps
 * `data` and throws `ApiError` (stable machine code) on non-2xx.
 */

import type {
  ChangePasswordRequest,
  LoginRequest,
  PasswordResetConfirmRequest,
  PasswordResetRequest,
  RegisterRequest,
  UpdateProfileRequest,
  WithdrawConsentRequest,
} from "./schema";
import type {
  ConsentState,
  LoginResult,
  MeResponse,
  OkResult,
  ProfileData,
  RegisterResult,
  SessionItem,
  WithdrawResult,
} from "./types";

/**
 * Current terms version (seed `system_settings.terms_current_version`,
 * arch §8.8.2). There is no public endpoint exposing it in Phase 1, so the
 * client carries the seeded value; an outdated acceptance is rejected by
 * the API with 422 `auth.terms_outdated`, which the register screen surfaces.
 */
export const TERMS_VERSION = "2026.12.29-1";

const BASE = "/api/v1";

export class ApiError extends Error {
  readonly status: number;
  readonly code: string;
  readonly details: unknown;

  constructor(status: number, code: string, message: string, details?: unknown) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.code = code;
    this.details = details;
  }
}

interface Envelope<T> {
  data: T;
  meta: { request_id: string };
  error: { code: string; message: string; details?: unknown } | null;
}

async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  const res = await fetch(BASE + path, {
    ...init,
    credentials: "include",
    headers: { "Content-Type": "application/json", ...(init.headers ?? {}) },
  });
  const body = (await res.json().catch(() => null)) as Envelope<T> | null;
  if (!res.ok) {
    const err = body?.error;
    throw new ApiError(
      res.status,
      err?.code ?? "unknown",
      err?.message ?? res.statusText,
      err?.details,
    );
  }
  return body!.data;
}

function post<T>(path: string, payload?: unknown): Promise<T> {
  return request<T>(path, {
    method: "POST",
    body: payload === undefined ? undefined : JSON.stringify(payload),
  });
}

export const api = {
  // --- auth (§21.1) ---
  register: (payload: RegisterRequest) => post<RegisterResult>("/auth/register", payload),
  verifyEmail: (token: string) =>
    post<OkResult>("/auth/verify-email", { token } satisfies { token: string }),
  login: (payload: LoginRequest) => post<LoginResult>("/auth/login", payload),
  logout: () => post<OkResult>("/auth/logout"),
  requestPasswordReset: (payload: PasswordResetRequest) =>
    post<{ sent: boolean }>("/auth/password-reset", payload),
  confirmPasswordReset: (payload: PasswordResetConfirmRequest) =>
    post<OkResult>("/auth/password-reset/confirm", payload),
  changePassword: (payload: ChangePasswordRequest) =>
    post<OkResult>("/auth/change-password", payload),

  // --- user (§21.2) ---
  me: () => request<MeResponse>("/users/me"),
  updateProfile: (payload: UpdateProfileRequest) =>
    request<{ profile: ProfileData }>("/users/me/profile", {
      method: "PUT",
      body: JSON.stringify(payload),
    }),
  listSessions: () => request<SessionItem[]>("/users/me/sessions"),
  killSession: (sessionId: string) =>
    request<OkResult>(`/users/me/sessions/${encodeURIComponent(sessionId)}`, {
      method: "DELETE",
    }),
  logoutAll: () => post<OkResult>("/users/me/sessions/logout-all"),

  // --- consents (§21.2) ---
  listConsents: () => request<ConsentState[]>("/consents"),
  withdrawConsent: (purpose: string, payload: WithdrawConsentRequest = {}) =>
    post<WithdrawResult>(`/consents/${encodeURIComponent(purpose)}/withdraw`, payload),
};
