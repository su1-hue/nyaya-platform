/**
 * Response-body types for the Phase 1 API (arch §21.1/§21.2).
 *
 * Request-body types live in the generated `./schema` (from OpenAPI);
 * the backend returns plain dicts for responses, so these are maintained
 * by hand against the architecture doc's response contracts.
 */

export type Role = "citizen" | "lawyer";
export type Language = "en" | "ta" | "fr" | "hi";

export interface UserSummary {
  /** Logical code, e.g. USR-000001 (never the surrogate key). */
  id: string;
  email: string;
  email_verified: boolean;
  role: Role;
  locale: string;
  mfa_enabled: boolean;
  last_login_at: string | null;
  created_at: string;
}

export interface ProfileData {
  full_name: string | null;
  phone: string | null;
  date_of_birth: string | null;
  preferred_language: Language;
  home_state_id: number | null;
  home_city_id: number | null;
  avatar_drive_file_id: string | null;
  bio: string | null;
}

export type ConsentPurpose =
  | "platform_terms"
  | "ai_processing"
  | "drive_access"
  | "lawyer_contact"
  | "marketing";

export interface ConsentState {
  purpose: ConsentPurpose;
  granted: boolean;
  version: string;
  granted_at: string;
  withdrawn_at: string | null;
  /** Present on GET /consents: audit row id of the withdrawal (null while granted). */
  audit_ref?: number | null;
}

export interface MeResponse {
  user: UserSummary;
  profile: ProfileData | null;
  consents: ConsentState[];
}

export interface RegisterResult {
  user_id: string;
  email_verified: boolean;
  verification_sent_at: string;
}

export interface LoginResult {
  session_cookie: string;
  user: {
    id: string;
    role: Role;
    email_verified: boolean;
  };
}

export interface SessionItem {
  id: string;
  device_hint: string | null;
  /** Always null — only a salted hash of the IP is stored (§22.4). */
  ip_range: null;
  created_at: string;
  last_seen_at: string;
  current: boolean;
}

export interface OkResult {
  ok: boolean;
}

export interface WithdrawResult {
  ok: boolean;
  effect: string;
}
