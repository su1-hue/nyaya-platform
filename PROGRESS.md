# NYAYA PLATFORM — PROGRESS.md

Living build checklist. Every phase and feature is listed in build order with its
verification method. An item is marked `[x]` **only** after it has been implemented,
built, tested (including re-running earlier tests), committed, and pushed.

- Last updated: 2027-01-01
- Branch: `main` · Remote: `origin` (github.com/su1-hue/nyaya-platform)
- Tags: one per completed phase (`phase-N`)

## Plan sources (authoritative)

| Doc | Path in repo | Role |
|---|---|---|
| Implementation documentation (998 lines) | `docs/plans/Nyaya_Complete_Implementation_Documentation.md` | Build sequence, folder structure, phase P0–P10 |
| System architecture (5227 lines, Edition 2) | `docs/plans/NAYA_SERVER_COMPLETE_SYSTEM_ARCHITECTURE.md` | Schema §8, API §21, case-number spec §32, decision register §35, phase plans §37 |

## Global decisions (contradiction resolutions)

Where the two plans conflict, the resolution below is used and flagged to the owner:

| # | Conflict | Resolution |
|---|---|---|
| G-1 | Arch §25 mandates `apps/{api,web,admin,marketing}` + `infra/`; impl doc §2 declares `public-nyaya/{frontend,backend}` + `secure-transfer/` + `private-nyaya/` + `shared/` + `infrastructure/` as "the agreed simplified structure" | **Impl doc top-level folders win.** Arch doc's internal layouts live inside `public-nyaya/backend/app` (core/db/modules/workers) and `public-nyaya/frontend/src`. |
| G-2 | Arch §19.1/§25 mandates a **separate** React admin app; impl doc tree has no admin folder | Admin app goes to `public-nyaya/admin` (built in Phase 7). |
| G-3 | Arch §25 lists `apps/marketing`; impl doc tree omits it | Static marketing site at `public-nyaya/marketing` (no build step). |
| G-4 | Two phase-numbering schemes: impl doc P0–P10 vs arch doc Phase 0–8 | **Arch doc Phase 0–8** (has the 15-field detailed plans §37.1–37.9). Impl doc P9 (Secure Transfer) and P10 (Private Nyaya) are post-launch segments mapped to the `secure-transfer/` and `private-nyaya/` folders — **not built before the Phase 8 launch gate**. |
| G-5 | Queue naming: impl doc §18 lists 6 (default, sync, extract, ai, reports, ops); arch §20.5 lists 4 (extract, ai, sync, default) | **Arch doc wins: 4 queues.** `reports`/`ops` tasks route to `default`. |
| G-6 | Case-number format: impl doc says don't hardcode until CD-1…CD-5 signed; arch §32 gives full spec, §35.5 planning rule says "building to the recommendations is safe" | Implement to the §35.1 recommendations (prefix `91` read from `system_settings.case_number_prefix`, 3-char division `CIV`/`CRI`, IST calendar day, sequence per day×state×division, NFKD slug ≤40). Format is config-driven so a later owner decision is a bounded change. |
| G-7 | `auth_identities`: arch marks [E] (not at launch); impl doc lists it in Phase 1 DB domains | **Skip at launch** ([E]); table added in a later phase. §33.1 confirms register does not write it. |
| G-8 | Admin MFA timing: impl doc Phase 1 includes admin MFA shell; arch O-12 gates it at Phase 6 | TOTP foundation (enroll/verify) built in Phase 1; step-up enforcement on admin mutations lands with the admin console in Phase 7. |
| G-9 | Table count: ~55 (impl doc) vs ~62 (arch Edition 2) | **Arch Edition 2 (~62)** — it is the corrected edition. |
| G-10 | MySQL vs Postgres | **MySQL 8.4** (mandate). |
| G-11 | CD-7 conflict: B-2 says Chennai + France from day one; CD-7/O-8 recommend India-only launch | India-only launch, FR schema-ready. Decided at Phase 7 gate — not blocking now. |
| G-12 | Arch §37.1 Phase 0 APIs: "GET /health, GET /api/v1/version only" | Add `/readyz` (DB+Redis readiness) as an operational extra; harmless and standard. |
| G-13 | Arch §8.3.1 `drive_connections.status` ENUM lacks `pending`, but §9.1/§21.5 OAuth flow needs pre-authorization rows while `refresh_token_enc` is NOT NULL | `pending` added to the ENUM (F2.1). |
| G-14 | Arch §6.8 Redis prefix list (`sess:`, `cache:`, `rl:`, `celery:`, `lock:`, `sse:`) predates the Phase 2 drive domain | New `dr:` prefix for drive-domain coordination keys: `dr:state:<state>` (OAuth single-use state, F2.2); access-token cache `dr:at:<connection_id>` arrives with F2.6. |

## Decision register status (arch §35)

Gate 0 (project start) — proceeding on documented recommendations per the §35.5
planning rule; owner may override at any gate:

| ID | Topic | Working default used |
|---|---|---|
| CD-1 | `91` prefix | Fixed constant, read from `system_settings.case_number_prefix` (default `91`) |
| CD-2 | Division code width | 3 chars: `CIV` / `CRI` |
| CD-3 | Date timezone in number | IST (Asia/Calcutta) calendar day |
| CD-4 | Sequence scope | per (day × state × division) |
| CD-5 | Name normalisation | NFKD → transliterate → `[A-Z0-9-]` slug ≤40 chars (SHA-256 suffix on truncation) |
| O-9 | Upload path | Direct-to-Drive only for originals |
| O-2 | Business framing | Full server architecture; AI compute swappable |

Later gates: Phase 3 → CD-8 · Phase 4 → O-1 · Phase 5 → CD-6, CD-9, O-3, O-5, O-7 ·
Phase 6 → O-10, O-12 · Phase 7 → CD-7, O-8, O-11 · Pre-launch → O-6 · Post-launch → CD-10.

---

## Phase 0 — Foundations (arch §37.1)

Goal: deployable, observable skeleton with CI/CD, secrets, environments, confirmed
external dependencies.

- [x] **F0.1 Repo scaffold** — folder tree per impl doc §2 (`public-nyaya/{frontend,backend}`, `secure-transfer/`, `private-nyaya/`, `shared/`, `infrastructure/`, `docs/`, `scripts/`, `.github/`), root `README.md`, `.gitignore`, `.env.example`, plan docs copied to `docs/plans/`.
  - Verify: tree present; `git status` clean; no `.env` tracked; `.env.example` lists every required var.
- [x] **F0.2 Backend skeleton** — `public-nyaya/backend`: FastAPI app, pydantic-settings config, JSON logging with `X-Request-Id`, error envelope `{data, meta, error}` with stable machine codes, router layout per §21 groups (auth, users, cases, categories, drive, documents, ai, conversation, lawyers, discovery, courts, payments, subscriptions, notifications, admin, internal), health endpoints `GET /healthz`, `GET /readyz`, `GET /api/v1/version`.
  - Verify: app imports and boots; `curl /healthz` 200; `/api/v1/version` returns name+version; `/readyz` reports DB/Redis checks; unit tests pass.
- [x] **F0.3 DB layer + Alembic baseline** — SQLAlchemy 2.0 engine/session, `system_settings` table (typed JSON values, versioned) + seed (`case_number_prefix='91'`, `drive_folder_template`, recommendation weights v1, T&C version).
  - Verify: `alembic upgrade head` from zero on real MySQL (Testcontainers); seed rows present; down/up idempotent.
- [x] **F0.4 Celery workers** — broker Redis 7, queues `extract`/`ai`/`sync`/`default` + beat, round-trip task.
  - Verify: worker round-trip test (eager + real Redis via Testcontainers); queue routing test.
- [x] **F0.5 Docker Compose** — `docker-compose.yml`: api, worker-extract, worker-ai, worker-sync, worker-default, beat, mysql 8.4 (utf8mb4), redis 7 (AOF everysec, maxmemory 4gb); prometheus+grafana under `observability` profile; backend `Dockerfile`.
  - Verify: `docker compose config` valid; `docker compose up` brings mysql/redis/api/worker to healthy; `/readyz` green inside the stack.
- [x] **F0.6 Frontend shell** — `public-nyaya/frontend`: React 19 + Vite + TS, react-router v7, TanStack Query, Zustand, i18next (en + ta), layout + landing page, error/loading conventions.
  - Verify: `pnpm build` (tsc + vite) passes; dev server renders landing page.
- [x] **F0.7 Marketing site** — `public-nyaya/marketing`: static HTML/CSS landing.
  - Verify: opens in browser; no build step required.
- [x] **F0.8 Synthetic seed data generator** — deterministic (fixed seed) generators for users, cases, documents, lawyers (JSON output; DB insertion wired when tables exist).
  - Verify: determinism unit test (same seed → byte-identical output); CLI run produces expected counts.
- [x] **F0.9 CI + test infrastructure** — GitHub Actions (backend: ruff, mypy, pytest unit; integration: pytest + Testcontainers MySQL/Redis; frontend: tsc + vite build), pytest markers, coverage baseline.
  - Verify: full local test run green (unit + integration); workflow YAML lint-valid; CI green on push.

**Phase 0 gate:** CI green, stack boots from compose, health green, seed deterministic.
→ commit per feature, push after each, then tag `phase-0` + push tag.

**Phase 0 notes (2027-01-01):**
- Tailwind + shadcn/ui intentionally deferred to Phase 1 (first real UI components); the shell uses plain CSS.
- Compose host port is configurable: `NYAYA_API_PORT` (default 8000). On this host port 8000 is held by an unrelated project, so verification used `NYAYA_API_PORT=8010`.
- `git push` to origin is currently blocked (HTTP 403 — credential account lacks write access); all Phase 0 commits are local and the push is queued until auth is fixed. See final report.

## Phase 1 — Identity & Consent (arch §37.2)

Goal: citizens and lawyers can register, verify, log in, manage sessions/profiles,
and exercise the consent ledger.

- [x] **F1.1 Identity migrations** — `users`, `user_profiles`, `user_sessions`, `user_consents`, `email_verifications`, `audit_logs` + gazetteer seed (states, districts, cities, localities).
  - Verify: alembic upgrade on Testcontainers; gazetteer counts sane; indexes present.
  - Done 2027-01-01: migration `0002` (12 tables, FK order, utf8mb4_0900_ai_ci, DATETIME(3), ENUMs); gazetteer seed 37 states / 38 TN districts / 38 cities / 32 Chennai localities; SPATIAL + FULLTEXT indexes; offline SQL verified; 30 unit + 9 integration tests green; ruff + mypy clean. Deviations noted: `centroid_point` NOT NULL on states/districts (MySQL forbids SPATIAL on nullable); MySQL SRID 4326 WKT is lat-first; `system_settings` collate aligned to §8.0.
- [x] **F1.2 Registration** — `POST /auth/register` (argon2id 19MiB/iter2/par1, T&C version check, consent capture, verification email, single TXN per §33.1).
  - Verify: integration test full flow; 409 `auth.email_exists`; audit row written.
  - Done 2027-01-01: `POST /api/v1/auth/register` — Argon2id (19 MiB / iter 2 / par 1, pinned in `app/services/password.py`), T&C check against `system_settings.terms_current_version`, consent capture into append-only `user_consents`, single-use SHA-256-hashed 30-min verification token, best-effort email after commit (SES via boto3 when configured, dev fallback otherwise), single TXN (users + user_profiles + user_consents + email_verifications + audit_logs). `logical_code` = `USR-<id:06d>` (arch §8.1.1). Migration `0003` swaps Phase-0 stand-in `tc_version` for the arch-canonical `terms_current_version` ("2026.12.29-1", §8.8.2). 422 `validation.error` envelope for pydantic failures; 409 `auth.email_exists`; 422 `auth.terms_outdated` / `auth.consent_required`. 50 unit + 15 integration tests green; ruff + mypy clean.
  - Note: arch §22.11/§22.6 name the binding consent purpose `account_and_data`, but the §8.1.5 ENUM (and migration `0002`) uses `platform_terms`; the ENUM is authoritative — registration requires `platform_terms` granted. Full name is derived from the email local-part as a placeholder (arch §21.1 omits a name field); real name set via `PUT /users/me/profile` (F1.7).
- [x] **F1.3 Email verification** — `POST /auth/verify-email` (single-use token).
  - Verify: happy path + wrong/expired token → 404 `auth.token_invalid`.
  - Done 2027-01-01: `POST /api/v1/auth/verify-email` — token looked up by SHA-256 hash, purpose-scoped (`verify_email`), single-use. Unknown/consumed/expired tokens all map to 404 `auth.token_invalid` (no oracle, §33.1). On success: `users.email_verified_at` set, token row marked `consumed_at` (kept, not deleted — §8.1.6 `attempts`/`consumed_at` columns exist for this), audit row `auth.email_verified`. Failed attempts increment `attempts`; at 5 the token is locked (`consumed_at` set, §22.2). 50 unit + 20 integration tests green; ruff + mypy clean.
- [x] **F1.4 Login / logout** — `POST /auth/login` (argon2 check, session cookie `nl_session` HttpOnly/Secure/SameSite=Lax, sliding expiry 30d citizen / 12h admin, brute-force lockout 5/15min), `POST /auth/logout`.
  - Verify: session isolation test; lockout after 5 failures; wrong creds → 401 `auth.invalid_credentials`.
  - Done 2027-01-01: `POST /api/v1/auth/login` — Argon2id check; unknown email, wrong password, and non-active accounts are all indistinguishable 401 `auth.invalid_credentials` (no existence oracle); 5 failures per (email, IP) → 15-min lock, 423 `auth.locked`, progressive backoff (15 min → 24 h cap, §22.2) in `app/services/lockout.py` (Redis `rl:login:*`, in-process fallback when Redis is down). Success issues the `nl_session` cookie (HttpOnly/Secure/SameSite=Lax/Path=/, 256-bit id), writes `user_sessions` (ip_hash, user-agent, device hint) with 30-day citizen / 12-hour admin expiry, sets `users.last_login_at`, audits `auth.login`, primes the Redis `sess:*` cache. `POST /api/v1/auth/logout` — soft revoke (`revoked_at`) + Redis evict + audit `auth.logout` + cookie cleared; missing/invalid cookie → 401 `auth.invalid_session`. `app/services/sessions.py` adds create/resolve/touch/revoke + the `get_current_user` dependency (sliding expiry persisted at most once per 60 s) reused by later features. `app/core/redis.py` = lazy client + availability probe. 60 unit + 28 integration tests green (integration now spins up MySQL 8.4 + Redis 7); ruff + mypy clean.
  - Notes: logout soft-revokes instead of the §21.1 "DELETE row" — the `revoked_at` column and §22.2 "single UPDATE + Redis flush" take precedence, keeping session history auditable. Lockout degrades to an in-process dict when Redis is unavailable (logged; the architecture assumes Redis, §6.8). Suspended/deleted/invited accounts get 401 `auth.invalid_credentials` (no oracle; §33.1 lists only 401/423 for login).
- [x] **F1.5 Password reset + change** — `POST /auth/password-reset` (always 200, no oracle), `/confirm` (single-use 30-min token, kills all sessions), `POST /auth/change-password`.
  - Verify: replay rejected; all other sessions invalidated; negative tests.
  - Done 2027-01-01: `POST /api/v1/auth/password-reset` — always 200 `{"sent": true}` (unknown emails behave identically, no oracle); issuance limited to 3 tokens/hour/user via Redis counter (`rl:reset:*`, §8.1.6; in-process fallback when Redis is down — `app/services/ratelimit.py`); each new token supersedes outstanding reset tokens (single live link per user, superseded rows kept with `consumed_at`); audit `auth.password_reset_requested`; email best-effort after commit (`reset_password_email`, 30-min wording). `POST /api/v1/auth/password-reset/confirm` — single-use SHA-256-hashed token, purpose `password_reset`, 30-min TTL; unknown/consumed/expired → 404 `auth.token_invalid` (no oracle, 5-attempt lock as in F1.3); on success: new Argon2id hash, **all user_sessions soft-revoked in one UPDATE + Redis flush** (§22.2 — a stolen session cannot survive the reset), audit `auth.password_reset`, single TXN. `POST /api/v1/auth/change-password` — authenticated; wrong current password → 401 `auth.wrong_password`; on success revokes every **other** session (the caller's survives, no mid-page logout), audit `auth.password_changed`. `app/services/sessions.py` gains `revoke_all_sessions` (single UPDATE, caller-owned TXN, optional `except_session_id`) + `evict_session_cache`. 69 unit + 38 integration tests green (10 new: full flow, no-oracle, wrong token, replay, expired, kill-all-sessions + cache flush, change happy, wrong current, other-sessions-only, 3/hour issuance limit); ruff + mypy clean.
  - Notes: 30-min reset-token TTL per §22.2 (security section) — overrides the §8.1.6 "1 h (reset)" comment, same resolution as F1.2. Reset issuance is counted only for existing active accounts; unknown-email spam is left to the general endpoint limiter (F1.10).
- [x] **F1.6 Session management** — `GET /users/me/sessions`, `DELETE /users/me/sessions/{id}`, `POST /users/me/sessions/logout-all`.
  - Verify: kill/logout-all evict Redis cache + DB rows.
  - Done 2027-01-01: `GET /api/v1/users/me/sessions` — active sessions only (unrevoked + unexpired), newest first, `[{id, device_hint, ip_range, created_at, last_seen_at, current}]` per §21.2; `ip_range` is null because only a salted IP hash is stored (§22.4 — no raw address to display). `DELETE /api/v1/users/me/sessions/{id}` — soft revoke + Redis evict + audit `user.session_revoked`; foreign/unknown/already-dead sessions → 404 `user.session_not_found` (object-level: no 403 oracle, §22.3). `POST /api/v1/users/me/sessions/logout-all` — revokes every session including the caller's (single UPDATE + Redis flush, §22.2) + audit `user.sessions_revoked_all`; the response is the last thing the dying cookie sees. Lives in `app/modules/users.py` (the §21.2 User group; F1.7/F1.8 land in the same module). 69 unit + 44 integration tests green (6 new: list shape + current flag, auth required, kill-one + cache flush + surviving session, foreign session 404, unknown session 404, logout-all kills everything); ruff + mypy clean.
- [x] **F1.7 Profile CRUD** — `GET /users/me`, `PUT /users/me/profile` with gazetteer validation.
  - Verify: unknown location → 422 `user.unknown_location`; valid update persists.
  - Done 2027-01-01: `GET /api/v1/users/me` — `{user, profile, consents}` per §21.2 (read-only: no audit, no TXN per §33.2); `user.id` is the API-facing `logical_code` (USR-…), consents are the latest row per purpose from the append-only ledger. `PUT /api/v1/users/me/profile` — `{display_name, phone?, language, home_state_id?, home_city_id?, home_locality_id?}` → `{profile}`; gazetteer validation per §33.2: unknown/inactive state, city, or locality, a city not in the given state (via districts join), or a locality not in the given city → 422 `user.unknown_location`; phone must be E.164 (`^\+[1-9]\d{7,14}$`) or null; language ∈ en/ta/fr/hi; single TXN + audit `user.profile_updated` (before/after). New `app/schemas/users.py`. 69 unit + 52 integration tests green (8 new: auth required, shape incl. platform_terms consent, happy update persists + reflects in GET, unknown state, unknown city, city/state mismatch, phone validation, bad language); ruff + mypy clean.
  - Notes: §21.2's request example lists `home_locality_id`, but the §8.1.2 `user_profiles` table has no locality column (FKs: users, states, cities only) — the table spec wins: the field is accepted and validated (matrix §33.2 says "states, cities, localities (validate)") but not persisted. No schema change made (architecture changes require owner sign-off).
- [x] **F1.8 Consent ledger** — `GET /consents`, `POST /consents/{purpose}/withdraw` (append-only rows, snapshot helper, sweep job enqueued).
  - Verify: withdrawal reflected in ledger + sweep job; snapshot immutability test.
  - Done 2027-01-01: `GET /api/v1/consents` — latest ledger row per purpose → `[{purpose, granted, version, granted_at, withdrawn_at, audit_ref}]` per §21.2 (read-only: no audit, no TXN); `audit_ref` points at the `audit_logs` row written at withdrawal (null while granted — the grant happened at registration). `POST /api/v1/consents/{purpose}/withdraw` — unknown purpose or nothing granted → 404 `consent.unknown_purpose`; otherwise an **append-only new row** with `consented=0` + `withdrawn_at=now` (the original row is never mutated, §22.6), audit `user.consent_withdrawn` (before/after + optional `reason`), single TXN, then the `consent_sweep` Celery job is enqueued on the default queue (best-effort after commit — a broker outage never fails the withdrawal). Response `{ok, effect}` with a per-purpose consequence string (§21.2). Already withdrawn → idempotent no-op (no duplicate row). New `app/modules/consents.py` (separate module because the §21.2 consent paths are `/consents`, not under `/users`) + `app/workers/tasks/sweep.py` (sweep skeleton: verifies the withdrawal row, runs registered per-purpose effect handlers — none exist yet; Drive = Phase 2, AI = Phase 4). 73 unit + 58 integration tests green (10 new: 4 unit — effects coverage, schema bounds, sweep routing; 6 integration — auth required, ledger shape, unknown purpose, no prior consent, append-only withdrawal + audit_ref + sweep message on the queue, idempotent re-withdraw); ruff + mypy clean.
  - Notes: the `uq (user_id, terms_version, purpose, consented_at)` constraint excludes `consented`, so the withdrawal row stamps its own `consented_at` (= withdrawal time); the acceptance history stays in the original row. `terms_snapshot_url` is carried over from the granted row (snapshot storage itself lands with the export/Drive work).
- [x] **F1.9 Audit log writer** — global writer, PII redaction on write.
  - Verify: audit rows present for every mutation in integration tests.
  - Done 2027-01-01: **PII redaction on write** (arch §22.4) in `app/services/audit.py` — `write_audit` sanitizes `before_state`, `after_state` and `reason` before insertion: email addresses are masked (first local char + `***@domain`), E.164 and Indian mobile numbers keep only the last 4 digits, and values under PII keys (phone/mobile/tel/dob/birth/password/passphrase/secret/token/apikey/aadhaar/pan/ssn/passport) are replaced wholesale with `***` (None stays None). Matching is segment-based on `_`, so flag keys like `email_verified` survive untouched. **Global wiring** (Phase 1 task "audit-log writer wired globally"): `write_audit` marks the current request as audit-handled (flag keyed by request id, safe across threadpool hops); new `app/core/audit_guard.py` middleware — installed innermost, inside the request-id middleware — writes a fallback `unaudited.mutation` row (own transaction, best-effort actor attribution from the `nl_session` cookie, `after_state={method, path, status}`, warning log) for any successful `/api/v1` mutation (POST/PUT/PATCH/DELETE → 2xx) that completed without an audit row, so "an audit row exists for every mutation" (Phase 1 DoD) is guaranteed structurally. The consent re-withdrawal no-op branch marks its request explicitly (intentional no-audit 2xx path, §33.2). 88 unit + 63 integration tests green (20 new: 15 unit — redaction matrix incl. nested structures/idempotency/flag mechanics/write_audit redaction; 5 integration — fallback row for an unaudited mutation, no row for a failed one, the full Phase 1 journey asserting exact audit counts for all 11 actions, PII redaction on real stored rows, no-op re-withdraw writes neither an audit nor a fallback row); ruff + mypy clean.
  - Notes: no §33 mutation endpoint is marked no-audit, so the fallback never conflicts with the matrix. The Celery app is a process-wide singleton, so `tests/conftest.py` repoints its broker/result URL + producer pool at each module's Redis container (without that, sweep messages published by a later module would go to the previous module's torn-down Redis).
- [x] **F1.10 Rate limiting** — auth 10/min/IP+email, general 300/min (Redis counters).
  - Verify: limiter test exhausts quota → 429.
  - Done 2027-01-01: new `app/core/rate_limit.py` — app-level FastAPI dependency (`create_app` wires `dependencies=[Depends(rate_limit_dependency)]`, so it runs before endpoint deps, i.e. before session auth) enforcing the arch §23.3 route classes: **auth** (10/min per IP+email) on exactly the three §33.1 endpoints marked rate-limited — register, login, password-reset (email parsed from the JSON body, never raises; body is cached so endpoint parsing is unaffected); **general** (300/min) on every other `/api/v1` request — per user when the `nl_session` cookie resolves, per IP when unauthenticated. Fixed one-minute Redis counters (`rl:` prefix, §6.8) built on the F1.5 primitives (`counter_key`/`get_counter` — Redis INCR+EXPIRE, in-process fallback, counter failure ⇒ allow). Over-limit → `429` with stable code `rate_limited` (§23.3/§24) + `Retry-After: 60` (full window = valid upper bound); `AppError` gained a `headers` field and the error handler forwards it. Limits are env-tunable (`NYAYA_AUTH_RATE_LIMIT_PER_MIN` / `NYAYA_GENERAL_RATE_LIMIT_PER_MIN`). 98 unit + 66 integration tests green (13 new: 10 unit — route-class set, email extraction/normalization, key composition (no PII in keys), reject shape, fixed-window semantics; 3 integration — auth window exhausts to 429 on the 11th attempt, general window exhausts to 429 on the 6th call for an authenticated user, `/healthz` + `/docs` unaffected by an exhausted `/api/v1` window); ruff + mypy clean.
  - Notes: §33.1 marks only register/login/password-reset as rate-limited, so the other auth endpoints (verify-email, reset-confirm, logout, change-password) fall into the general class — matching the matrix exactly. Fixed-window counters (not sorted-set sliding windows) are the Phase 1 resolution of the §6.8 "sliding window" wording: the counter TTL *is* the window, and §23.3's numbers are per-minute caps, so the behaviour matches at the boundary cost of one burst per window edge. Later-phase classes (AI chat 20/min, uploads 20/hour, admin 600/min) are added in their own phases by extending `AUTH_LIMITED_PATHS`/adding classes here.
- [x] **F1.11 Frontend** — auth screens (register w/ consent checkboxes, login, verify, reset), account settings (profile, sessions, logout-all), consent center.
  - Verify: Playwright-free manual check + build passes; API client generated from OpenAPI.
  - Done 2027-01-01: `public-nyaya/frontend` — React 19 + TS + Vite SPA (TanStack Query, zustand, react-router v7, i18next en/ta). **API client**: `openapi.json` exported from the backend (18 paths); request-body types generated into `src/api/schema.d.ts` by `scripts/gen-api.mjs` (`pnpm gen:api`) — a pure-JS OpenAPI→TS emitter, because `openapi-typescript@7.13.0` (latest) crashes on the scaffold's TypeScript 7.1.2 native API (`ts.factory` undefined); response-body types hand-maintained in `src/api/types.ts` against the §21.1/§21.2 contracts (backend returns plain dicts). `src/api/client.ts` unwraps the `{data, meta, error}` envelope, throws `ApiError` (stable machine code) on non-2xx, same-origin `/api/v1` with `credentials: "include"` (cookie is HttpOnly). **Auth state**: zustand store (`src/state/auth.ts`) hydrated from `GET /users/me` at boot; 401 → anonymous; transient errors keep prior state. `RequireAuth` guard redirects anonymous users to `/login` and never flashes content. **Screens**: Register (email/password/language/role, required T&C checkbox carrying `TERMS_VERSION`, 4 optional consent checkboxes with consequence hints; surfaces `auth.terms_outdated`, `auth.email_exists`, 429), Verify-email (token paste → success → login), Login (surfaces `auth.locked`, 429, generic 401 — no oracle), Forgot-password (always "sent" confirmation, no oracle), Reset-password (token + new password + confirm; success → login, since the reset kills every session), Account (identity `<dl>` with verified badge + links, profile form display_name/phone/language, password change), Sessions (TanStack Query table, per-row revoke except current, logout-all → clear store → /login; `ip_range: null` never displayed), Consent centre (5 purpose cards with granted/withdrawn/never-granted badge, version + timestamps, two-step confirm withdraw, invalidates `["consents"]` + `["me"]`). Header nav (anonymous: Sign in + Register; authenticated: email + logout) and full en/ta dictionaries. Dev proxy `/api` → `NYAYA_API_URL` (default `http://localhost:8010`) so cookie auth is same-origin. **Verified**: `pnpm lint` (oxlint) + `pnpm build` (`tsc -b && vite build`) clean; manual journey through the dev proxy against the compose API — register → login → me → sessions → consents → withdraw (append-only row + `audit_ref` + effect) → profile update → verify-email (valid/reuse/wrong: no-oracle 404s) → password-reset request/confirm (old session dies, new login works) → logout → 401.
  - Notes: (1) `TERMS_VERSION = "2026.12.29-1"` is carried as a client constant — no public endpoint exposes the current terms version in Phase 1; an outdated acceptance is rejected by the API with 422 `auth.terms_outdated`, which the register screen surfaces. (2) Profile home state/city/locality are deliberately absent from the Phase 1 form: there is no public gazetteer lookup endpoint yet, so the UI cannot offer valid ids (the API still validates and persists them once one exists). (3) Admin login shell with mandatory MFA is a Phase 7 deliverable (G-2: separate `public-nyaya/admin` app) and is intentionally not part of this SPA. (4) `dist/` is gitignored; the build is reproducible via `pnpm build`.
- [x] **F1.12 Negative isolation tests** — wrong token, expired token, cross-user session access.
  - Verify: §21.1/§21.2 endpoints pass negative suite; audit rows present for every mutation.
  - Done 2027-01-01: `tests/test_negative_isolation_integration.py` — 20 integration tests on real MySQL 8.4 + Redis 7: token negatives (wrong/expired/consumed verify tokens all 404 `auth.token_invalid` with no oracle; verify + reset tokens bound to the issuing user only), login negatives (wrong-password body byte-identical to unknown-email body; 6th attempt → 423 `auth.locked` even with the right password; forged pre-set `nl_session` never survives login — no row created, new id issued), reset/change negatives (wrong/expired confirm tokens leave passwords untouched; wrong current password → 401 `auth.wrong_password`), session negatives (missing/garbage/revoked/expired cookies all 401 `auth.invalid_session`; expired case evicts the warm `sess:*` cache entry to prove the DB path), cross-user isolation (A's DELETE of B's session → 404 `user.session_not_found` with B alive; logout-all kills only the caller's sessions; profile writes and consent withdrawals strictly scoped — no 403 oracle anywhere), plus a happy-mutations test so the final audit test can assert COUNT > 0 for all 11 Phase 1 audit actions (`auth.register` … `user.consent_withdrawn`) — the Phase 1 gate's "audit row for every mutation". Suite: 184 passed (98 unit + 86 integration); ruff clean, mypy clean (60 app files).

**Phase 1 gate:** new user completes the whole identity journey; withdrawn consent
reflected in ledger + sweep. → tag `phase-1`.

## Phase 2 — Drive Connection (arch §37.3)

Goal: users connect Google Drive; LegalLib tree bootstrapped; encrypted tokens; sync
sweep — zero-storage is real.

- [x] **F2.1 Drive migrations** — `drive_connections`, `drive_folders`, `drive_permissions`, `drive_sync_logs`.
  - Verify: alembic upgrade; `slot_code` structural columns present.
  - Done 2027-01-02: `app/db/models/drive.py` (4 models) + `alembic/versions/0004_drive_domain.py`, applied to the compose DB (`alembic current` → `0004 (head)`). **G-13**: `drive_connections.status` ENUM gains `pending` beyond §8.3.1 (the §9.1/§21.5 OAuth flow inserts pre-authorization rows while `refresh_token_enc` is NOT NULL). `slot_code` varchar(80) NOT NULL on `drive_folders`; `drive_id` unique; `uq_drive_folders_slot` (connection_id, parent_id, slot_code); DESC indexes on `drive_sync_logs` (newest-first scans); FKs to users/drive_connections/self; **no FK** on `case_id` (×2) or `document_id` — Phase 3 tables (same pattern as `audit_logs.case_id`). `drive_documents`/`document_versions` (§8.3.3–8.3.4) deferred to Phase 3. Root-row uniqueness is app-enforced (bootstrap idempotency, §9.3) because MySQL unique indexes treat NULL `parent_id` as distinct. `tests/test_drive_schema_integration.py` — 12 integration tests on real MySQL 8.4: table presence, `slot_code`/token column types, all ENUM values (incl. G-13 `pending`), unique constraints + named indexes + DESC direction, FK map, `created_at`/`updated_at` on every table, and functional constraint-firing tests (duplicate (user, google_subject) rejected, duplicate slot under same parent rejected, bogus `connection_id` rejected). Suite: 196 passed (98 unit + 98 integration); ruff clean, mypy clean (61 app files).
- [x] **F2.2 OAuth flow** — `POST /drive/connect` (state + PKCE, min scope `drive.file`), `GET /drive/callback` (scope assertion, code exchange).
  - Verify: mock-Google integration tests: state mismatch → 400, scope creep rejected.
  - Done 2027-01-02: `app/services/drive_crypto.py` (AES-256-GCM envelope: per-row 256-bit DEK, KEK from `NYAYA_DRIVE_TOKEN_KEK` base64 secret, blob = `dek_nonce(12) ‖ wrapped_dek(48) ‖ token_ct`, `token_key_version` plumbed for F2.3 rotation, `destroy_tokens` in-place zeroing for F2.6), `app/services/google_drive.py` (single choke point for all outbound Google calls — the F2.6 circuit breaker wraps here; `pkce_pair` S256, `build_authorize_url`, `assert_scopes`, `parse_id_token`, injectable `MockTransport` for tests), `app/services/drive_oauth.py` (256-bit single-use `state`, Redis `dr:state:<state>` GETDEL with 600s TTL — **G-14** new `dr:` prefix; in-memory fallback when Redis is down), `app/schemas/drive.py`, `app/modules/drive.py` (connect/callback/accounts). **Scopes (§9.2)**: `drive.file` → `openid` + app-scoped Drive scope (default); `drive.readonly` → `openid` + read-only scope. `openid` is an implementation necessity — the `sub` claim is the `google_subject` stored per §8.3.1. **id_token**: claim validation only (iss ∈ accounts.google.com, aud == client_id, exp/iat with 60s skew, sub present); no JWKS signature check — the confidential-client code exchange over TLS at the token endpoint is the trust boundary, and the id_token is only ever accepted from that response. **Duplicate semantics**: `POST /drive/connect` → 409 `drive.already_connected` iff a `pending` row already exists for the user (in-flight flow); the callback **adopts any existing row** for `(user_id, google_subject)` per §9.9 reconnect (revoked → active, tokens re-encrypted) and retires the pending row — so a second connect for an already-connected Google account is a legitimate re-auth, not an error. **Machine codes**: §33.1's `drive.state_mismatch` (400, uniform for unknown/reused/missing state — no oracle) and `drive.already_connected` (409) plus new `drive.scope_creep` (400 — full Drive scope or any scope beyond the requested set, or missing `drive.file`), `drive.exchange_failed` (502), `drive.invalid_id_token` (400). Callback: exchange → scope assert → id_token → userinfo → encrypt → activate → audit `drive.connected` → `send_task(app.workers.tasks.sync.drive_bootstrap_tree, [connection_id])` (task body lands in F2.4) → 302 to `{public_base_url}/drive?connected={id}`. `GET /drive/accounts` implemented early as part of the OAuth API surface (§21.5 row): per-connection `{connection_id, account_email, scope_level, status, root_folder_ready}` (ready = root `drive_folders` row with `status='created'`). `tests/test_drive_oauth_unit.py` — 25 unit tests (PKCE math, state single-use/expiry, scope mapping, authorize URL, scope assertion incl. full-scope rejection, id_token claim matrix, crypto round-trip/tamper/wrong-KEK/unknown-version/budget/destroy, KEK misconfig). `tests/test_drive_oauth_integration.py` — 13 integration tests on real MySQL 8.4 + Redis 7 against a MockTransport Google: connect (201, URL params, pending row, `dr:state:*` TTL ≤ 600, audit `drive.connect_started`), auth required, in-flight dup 409, callback happy path (302, row active, ciphertext ≠ plaintext and decrypts back with the KEK, state consumed, audit `drive.connected`, bootstrap message on the `sync` queue with task name + args), unknown state 400, missing params 400, state reuse 400, scope creep 400 with row left pending, bad code 502, orphaned state (pending row deleted mid-flow) 400, reconnect adopts existing row (count unchanged, revoked → active, pending retired), accounts listing + cross-user isolation + auth required. Suite: 234 passed (123 unit + 111 integration); ruff clean, mypy clean (65 app files).
- [x] **F2.3 Token encryption** — AES-256-GCM envelope (KEK in secrets, per-row DEK, `token_key_version`).
  - Verify: crypto round-trip + KEK rotation test; **no plaintext token in DB dump** (dump-grep test).
  - Done 2027-01-02: the envelope itself landed in F2.2; F2.3 makes it **multi-version** per §9.5 ("rotate KEK → re-wrap all rows in batches → verify"). Config: `NYAYA_DRIVE_TOKEN_KEK` = current KEK, `NYAYA_DRIVE_TOKEN_KEY_VERSION` (default 1), archived KEKs in `NYAYA_DRIVE_TOKEN_KEK_V<n>` env vars (n < current; archived ≥ current rejected at load). `app/services/drive_crypto.py` rewritten: `load_keks()` (current + archives), `load_kek(version)` (selects by version, refuses unconfigured), `encrypt_refresh_token(…, key_version=)` defaults to current, `decrypt_refresh_token` selects the KEK by the row's stored `token_key_version` (the old single-version guard is obsolete), `rewrap_blob(stored, nonce, old_v, new_v, keks)` — unwraps the DEK under the old KEK, decrypts the token (proving the old layer intact), re-wraps the **same DEK** under the new KEK with a fresh 12-byte nonce, verifies the new wrapping round-trips; token ciphertext + `token_nonce` byte-identical after re-wrap. `app/services/drive_rotation.py`: `rotate_all_rows(db, batch_size=500)` — selects only `status IN ('active','pending')` rows with non-empty ciphertext still under an older version (pending rows carry no ciphertext; revoked rows are handled by §22.7 destruction — re-wrapping dead ciphertext would surface as spurious failures), per-row re-wrap + verify before commit, failed rows left untouched and counted, commit per batch, breaks when a batch makes zero progress (no infinite loop). Beat job `drive-token-key-rotation` → `app.workers.tasks.sync.drive_rotate_tokens` daily 03:15 (idempotent no-op once all rows are current, so a fixed cadence is safe). Operator procedure: publish new KEK → bump `NYAYA_DRIVE_TOKEN_KEY_VERSION` → archive old as `V<n>` → beat completes the re-wrap → drop the archive. `tests/test_drive_rotation_unit.py` — 17 unit tests (single/archived/chained KEK loads, bad-base64/wrong-size/archived-≥-current rejected, version selection, re-wrap round-trip with token-layer bytes identical + old KEK fails, chained v1→v2→v3, same-version/missing-old/missing-new/tampered/truncated raise). `tests/test_drive_rotation_integration.py` — 6 integration tests on real MySQL 8.4 + Redis 7 (mock Google): connect under v1, rotation to v2 via the beat task (`rotated: 1, failed: 0`, version bumped, `blob[60:]` identical, `blob[:60:]` changed, decrypts under KEK2, old KEK raises), no-op when all current, chained v2→v3, pending + destroyed rows skipped, and the **dump-grep test** — every cell of every table rendered as hex and as text, asserted to contain neither the plaintext refresh token nor its hex form. Suite: 257 passed (140 unit + 117 integration); ruff clean, mypy clean (66 app files).
- [ ] **F2.4 `drive.bootstrap_tree` worker** — idempotent LegalLib root + case slots; `drive_folders.status` drives retries.
  - Verify: double-run test; partial failure leaves `pending` and recovers (mock Drive).
- [ ] **F2.5 Sync sweep** — read-only metadata walk, deletion detection, `drive_sync_logs`.
  - Verify: deleted root folder detected within one sweep; sweep diff test.
- [ ] **F2.6 Disconnect / resync + circuit breaker** — remote revocation best-effort after commit; breaker opens after 5×502/503 in 30s.
  - Verify: disconnect destroys tokens locally; breaker state-machine test (F-2 refresh storm).
- [ ] **F2.7 Frontend** — connect screen (permission explainer), accounts screen (status, last sync, resync), sync-paused badge.
  - Verify: build passes; connect → accounts flow renders.
- [ ] **F2.8 Drive E2E** — connect → root folder exists → disconnect → tokens destroyed → reconnect.
  - Verify: E2E against mock/staging Drive.

**Phase 2 gate:** connect/disconnect cycle clean; deleted root detected; no plaintext
tokens in dump. → tag `phase-2`.

## Phase 3 — Citizen Case Management (arch §37.4)

Goal: citizen core — case with standardized number, Drive folder, document upload,
timeline/progress, privacy.

- [ ] **F3.1 Cases + courts migrations** — §8.2 cases domain (12 tables incl. `case_number_sequences`, `case_status_history`), `case_pending_actions`, §8.6 courts (5 tables), gazetteer top-ups.
  - Verify: alembic upgrade; FK/index audit.
- [ ] **F3.2 Case-number generator** — `91-SS-D-YYMMDD-CCCC-NAME` (≤62, VARCHAR(80)); allocation via `INSERT … ON DUPLICATE KEY UPDATE last_seq = LAST_INSERT_ID(last_seq+1)` inside the case-creation TXN; `UNIQUE(case_number)` final guard; overflow at 9999 → 409 `case.sequence_exhausted`.
  - Verify: **T1–T15 all green** (concurrency, overflow, normalisation, immutability, rollback, deep-link, draft pruning).
- [ ] **F3.3 Case creation TXN** — consent gate, category/division check, sequence allocation, `cases`+`case_events`+`case_playbook_state`+audit, enqueue `drive.bootstrap_tree`.
  - Verify: atomicity test (inject failure mid-TXN → no partial rows); 50 parallel creates → unique numbers, no gaps.
- [ ] **F3.4 Case read/update** — `GET /cases`, `GET /cases/{id}`, `PATCH /cases/{id}` (title only — **never** case_number; lint rule).
  - Verify: cross-user read → 404 (not 403); case_number immutable (no setter, test T11).
- [ ] **F3.5 Category tree service + admin editor** — divisions/categories/subcategories, M:N `case_category_divisions`; changes affect new cases only.
  - Verify: mismatch → 422 `category_division_mismatch`; admin CRUD audited.
- [ ] **F3.6 Court registry + bulk import** — 25 HCs (28 seat rows) + SC seeded; `court_levels` vs `court_bench_types` separate; import dry-run capable.
  - Verify: seed counts; import per-row error list; `court.bench_not_applicable` 422.
- [ ] **F3.7 Upload-credential minting** — folder-scoped, 900s TTL, Redis single-use counter, quota pre-check.
  - Verify: bad slot → 422 `doc.bad_slot`; quota → 402 `doc.quota`; TTL expiry.
- [ ] **F3.8 import-complete** — idempotent `(case_id, drive_file_id)`; metadata verify; single TXN.
  - Verify: replay is a no-op (T-9); missing file → 404 `doc.not_found_in_drive`.
- [ ] **F3.9 Timeline** — curated/manual entries, verify action.
  - Verify: create/verify flow; events appended.
- [ ] **F3.10 Playbook state + missing-doc register** — progress %, missing docs, resolve action.
  - Verify: progression test; resolve updates register + events.
- [ ] **F3.11 Privacy: export + account deletion** — `POST /privacy/export` (job), `POST /privacy/delete-account` (14-day grace → tombstone, financial records survive PII-redacted).
  - Verify: export job runs; deletion cascade + Drive cleanup job after commit.
- [ ] **F3.12 Frontend** — case wizard, citizen dashboard (grid, progress ring, next action), case tabs (documents/timeline/progress), category+court pickers, privacy center.
  - Verify: build passes; wizard → number → folder → upload journey renders.
- [ ] **F3.13 Ownership-isolation negative suite** — user A gets 404 on user B's resources, parametrized per endpoint.
  - Verify: suite green for every owner-scoped endpoint.

**Phase 3 gate:** T1–T15 green in CI; isolation suite green; citizen creates a case,
sees number + folder, uploads 3 documents. → tag `phase-3`.

## Phase 4 — AI Processing (arch §37.5)

Goal: documents become traceable knowledge — extraction, analysis, summaries, chat —
with fact-traceability (B-8) and tmpfs-only original handling (§34.1).

- [ ] **F4.1 AI migrations** — extraction/analysis tables, `ai_summaries`, `ai_jobs`, `ai_calls`, conversations (`conversation_sessions`, `conversation_messages`).
  - Verify: alembic upgrade.
- [ ] **F4.2 Extract worker** — download → tmpfs → PyMuPDF → PaddleOCR (ta+en, ≥90% gate) → Tesseract fallback → chunks (~512 tok / 128 overlap, page-aware) → wipe (finally-block + boot sweep).
  - Verify: pipeline on synthetic docs (text + scanned image); tmpfs dir empty after run.
- [ ] **F4.3 `ai_jobs` state machine** — queued→running→done/failed, lease, retry, requeue, beat reaper.
  - Verify: kill worker mid-job → requeue → clean re-run (F-3).
- [ ] **F4.4 AI worker** — facts, metadata, summary drafts; citation gate (uncited → retry once → `needs_review`); confidence floor 0.6; 7-layer hallucination defense.
  - Verify: citation integrity (every fact → source page); needs_review path.
- [ ] **F4.5 Context assembly + chat SSE** — §15.3 assembly, streaming, rolling summaries every ~20 msgs, final-row persistence.
  - Verify: "what did we discuss yesterday?" answered from history without reprocessing.
- [ ] **F4.6 Summary accept/regenerate** — versioned, supersede chain.
  - Verify: accept → 409 on re-accept; regenerate enqueues job.
- [ ] **F4.7 `ai_calls` ledger + cost accounting** — hash+size (not content), `usage_ledger`.
  - Verify: ledger complete for every model call; cost-per-case sanity check.
- [ ] **F4.8 Consent gating** — `ai_processing` consent gates every model call; withdrawal stops new jobs (workers re-check).
  - Verify: withdrawal mid-pipeline stops queued jobs.
- [ ] **F4.9 Frontend** — analysis view (citations, needs-review), summary cards, chat pane (SSE, citation chips, disclaimer), job progress.
  - Verify: build passes; streaming renders.
- [ ] **F4.10 Eval gate** — 50-query × 4-language golden set (fact-recall ≥90%, citation-validity 100%, Tamil OCR ≥90%), prompt-injection suite, nightly traceability audit.
  - Verify: eval gate green; audit passes.

**Phase 4 gate:** pipeline E2E green; crash-recovery green; ledger complete. → tag `phase-4`.

## Phase 5 — Lawyer Marketplace (arch §37.6)

Goal: lawyers onboard; citizens discover them honestly (Recommended = merit, Premium
= badge, CD-9); enquiries flow with consent snapshots.

- [ ] **F5.1 Lawyer migrations** — 9 lawyer tables + `pricing_plans` seed (premium placeholder, O-3).
  - Verify: alembic upgrade.
- [ ] **F5.2 Lawyer registration + onboarding** — `POST /auth/register?role=lawyer` (users+lawyers+lawyer_profiles+consents).
  - Verify: 1:1 user↔lawyer; audit row.
- [ ] **F5.3 Profile/qualifications/areas/locations CRUD** — gazetteer-validated; ≤10 areas; photo/cert refs validated against `drive_documents`.
  - Verify: unknown locality → 422; areas limit → 422 `lawyer.areas_limit`.
- [ ] **F5.4 Bar verification queue + admin decision** — manual review at launch (O-7); evidence in lawyer's own Drive (time-boxed admin read grants).
  - Verify: submit → decide → notification; `verification.decided` 409.
- [ ] **F5.5 Discovery scoring** — composite score weights v1 (geo .35, spec .25, verification .15, completeness .15, availability .10) in `system_settings` (versioned); SPATIAL geo search; Premium (badge only, CD-9) + Recommended sections; impression logging.
  - Verify: scoring determinism + weight-sum validation; ranking stability on synthetic population.
- [ ] **F5.6 Enquiry flow** — consent snapshot, rate limit 3/day/lawyer, respond/decline.
  - Verify: lifecycle tests; `enquiry.rate_limited` 429.
- [ ] **F5.7 Premium subscription state** — plan selection; `premium_status='active'` iff active subscription w/ `expires_at>now`; expiry → drops to Recommended.
  - Verify: invariant test; refund/suspension → removed from both sections.
- [ ] **F5.8 Frontend** — lawyer dashboard, editors, verification status; citizen search (filters, Recommended/Premium distinction), enquiry composer + inbox.
  - Verify: build passes; onboarding → search → enquiry journey renders.
- [ ] **F5.9 Negative suite** — zero cross-lawyer data leakage; invisible/suspended → 404.
  - Verify: suite green.

**Phase 5 gate:** discovery E2E green; weights changeable from admin without deploy. → tag `phase-5`.

## Phase 6 — Payments & Notifications (arch §37.7)

Goal: money and messages — report tiers, premium subscriptions, refunds, notification
center.

- [ ] **F6.1 Payment + notification migrations** — `payments`, `invoices`, `refunds`, `subscriptions`, `notifications`.
  - Verify: alembic upgrade; `gateway_event_id` UNIQUE.
- [ ] **F6.2 Payment intent** — `POST /payments/intent` (Razorpay behind `PaymentProvider`), idempotency key.
  - Verify: duplicate intent → 409 `payment.duplicate_intent`; order created.
- [ ] **F6.3 Webhook handler** — HMAC verify, `gateway_event_id` idempotency, single grant TXN, entitlement routing (report / premium / senior review).
  - Verify: replay storm (10× same event → one grant); bad signature → 400 + alert.
- [ ] **F6.4 Invoices + payment history** — `GET /payments`, `GET /invoices/{id}`.
  - Verify: owner-scoped reads; 404 cross-user.
- [ ] **F6.5 Refunds** — admin, `refunds` table, gateway call after commit, ≤ paid.
  - Verify: `refund.exceeds_paid` 409; refund → subscription revoked → badge removed.
- [ ] **F6.6 Notification service** — create, read, read-all, unread counts (Redis cache).
  - Verify: fan-out test; deep links resolve.
- [ ] **F6.7 Premium-expiry sweep** — beat job; expiry → Recommended; refund/suspension → removed.
  - Verify: sweep transition test.
- [ ] **F6.8 Frontend** — checkout flow, payment history + invoices, notification bell, premium status/renewal screens.
  - Verify: build passes; purchase cycle renders.
- [ ] **F6.9 Idempotency + entitlement tests** — replay, out-of-order; every entitlement change audit-logged.
  - Verify: suite green.

**Phase 6 gate:** full purchase cycle in staging sandbox; replayed webhook changes
nothing; refund reverses entitlement within one sweep. → tag `phase-6`.

## Phase 7 — Reports, Admin & Analytics (arch §37.8)

Goal: traceable reports + full admin console + analytics.

- [ ] **F7.1 Report assembler** — tiers by document volume (B-4), facts cited to pages, senior-review block; PDF in tmpfs → signed download link 24h.
  - Verify: ₹3,999 report renders with 100% of claims cited.
- [ ] **F7.2 Report viewer** — citations, page jumps, print.
  - Verify: build passes; page jumps work.
- [ ] **F7.3 Admin console** — users, lawyers, verification, categories, courts, premium, settings, recommendation weights (all A-modules).
  - Verify: admin CRUD + audit trail completeness.
- [ ] **F7.4 Admin MFA step-up + role matrix** — TOTP step-up on every admin mutation; roles citizen/lawyer/admin.support/ops/finance/super.
  - Verify: role-matrix tests; mutation without step-up rejected.
- [ ] **F7.5 Analytics** — nightly snapshot jobs, dashboards, PII redaction.
  - Verify: snapshot vs raw tables reconciliation test (row-exact).
- [ ] **F7.6 Audit explorer** — filter by actor/action/target/date.
  - Verify: finds any seeded mutation.
- [ ] **F7.7 Admin app** — `public-nyaya/admin` React app (separate from citizen/lawyer SPA).
  - Verify: build passes; §36.3 admin journey renders.
- [ ] **F7.8 Export bundles** — privacy export completeness.
  - Verify: bundle completeness test.

**Phase 7 gate:** admin performs every §36.3 step; report citation test green;
analytics reconcile. → tag `phase-7`.

## Phase 8 — Hardening & Launch (arch §37.9)

Goal: prove under load and in failure, close compliance, cut over to production.

- [ ] **F8.1 k6 load profiles** — auth, search, chat, upload-credential at 10×.
  - Verify: p95 < 300 ms at 2× peak.
- [ ] **F8.2 Chaos drills** — kill api/worker/mysql-primary per §34.4 scenarios.
  - Verify: zero data-loss in any scenario.
- [ ] **F8.3 Backup/restore drill** — DB + KEK + config; RPO ≤ 24h, RTO ≤ 4h.
  - Verify: restore to clean instance in < 1 h.
- [ ] **F8.4 Alert tuning** — Prometheus rules, Sentry triage.
  - Verify: alert fires on induced failure.
- [ ] **F8.5 Performance pass** — index review, N+1 hunt, pool sizing, partitioning check (audit_logs, ai_calls monthly).
  - Verify: perf benchmarks before/after.
- [ ] **F8.6 OpenAPI freeze** — additive-only rule; client regeneration.
  - Verify: contract diff check in CI.
- [ ] **F8.7 Security review** — §34.3 threat model walked line by line; secret rotation; DPDP consent-record export test.
  - Verify: review checklist signed.
- [ ] **F8.8 Coverage gates** — ≥80% services, 100% case-number + payment idempotency modules.
  - Verify: coverage report in CI.
- [ ] **F8.9 Full regression** — all phases green twice in a row; Playwright full journeys (§36.1–36.3); k6 soak 4h at 2× peak.
  - Verify: regression suite ×2.
- [ ] **F8.10 Launch checklist + runbook v1** — incident, rollback, data deletion, gateway incident; on-call rota.
  - Verify: checklist signed; runbook reviewed.

**Phase 8 gate:** all §26 launch-gate items ticked. → tag `phase-8` (LAUNCH).

## Post-launch (NOT built before Phase 8 gate)

- [ ] **P9 Secure Transfer** — `secure-transfer/` segment (impl doc P9).
- [ ] **P10 Private Nyaya** — `private-nyaya/` segment; firm model per CD-10 (separate deployment per firm).

---

## Changelog

| Date | Event |
|---|---|
| 2026-12-31 | PROGRESS.md created; both plans read in full; G-1…G-12 resolutions recorded; Phase 0 started. |
| 2027-01-01 | Phase 0 complete: F0.1–F0.9 committed (`5216d05`…`563a5c4`); 25/25 backend tests green (unit + Testcontainers MySQL 8.4), ruff + mypy clean, frontend lint + build green, compose stack live with `/readyz` ok and all 4 seeds verified in-network. Tag `phase-0` pushed (origin 403 cleared on its own). |
| 2027-01-01 | F1.1 identity migrations + gazetteer seed committed and pushed: migration `0002` (12 tables incl. gazetteer with SPATIAL/FULLTEXT indexes, `POINT SRID 4326`), seed 37/38/38/32 rows; 30 unit + 9 integration tests green, ruff + mypy clean. |
| 2027-01-01 | F1.2 registration endpoint: `POST /api/v1/auth/register` (Argon2id pinned, T&C version check, consent capture, hashed single-use token, SES/dev email, single TXN + audit); migration `0003` aligns T&C key to arch §8.8.2 (`terms_current_version`); 50 unit + 15 integration tests green, ruff + mypy clean. |
| 2027-01-01 | F1.3 email verification: `POST /api/v1/auth/verify-email` (single-use hashed token, 404 `auth.token_invalid` no-oracle, 5-attempt lock, audit `auth.email_verified`); 50 unit + 20 integration tests green, ruff + mypy clean. |
| 2027-01-01 | F1.4 login/logout: `POST /api/v1/auth/login` (no-oracle 401, 5/15-min lockout with progressive backoff, `nl_session` cookie, 30d/12h sliding sessions, Redis `sess:*` cache) + `POST /api/v1/auth/logout` (soft revoke + evict); new `sessions`/`lockout`/`redis` services + `get_current_user` dependency; 60 unit + 28 integration tests green (MySQL 8.4 + Redis 7), ruff + mypy clean. |
| 2027-01-01 | F1.5 password reset + change: `POST /api/v1/auth/password-reset` (always-200 no-oracle, 3/hour/user Redis counter, token supersession) + `/confirm` (single-use 30-min token, kills ALL sessions, single TXN) + `POST /api/v1/auth/change-password` (401 `auth.wrong_password`, revokes other sessions only); new `ratelimit` service + `revoke_all_sessions` helper; 69 unit + 38 integration tests green (MySQL 8.4 + Redis 7), ruff + mypy clean. |
| 2027-01-01 | F1.6 session management: `GET /api/v1/users/me/sessions` (active-only list, `current` flag, null `ip_range` per §22.4) + `DELETE /api/v1/users/me/sessions/{id}` (soft revoke + evict, 404 `user.session_not_found` for foreign/unknown) + `POST /api/v1/users/me/sessions/logout-all` (single UPDATE + Redis flush, caller included); new `users` module (§21.2 group); 69 unit + 44 integration tests green (MySQL 8.4 + Redis 7), ruff + mypy clean. |
| 2027-01-01 | F1.7 profile CRUD: `GET /api/v1/users/me` ({user, profile, consents}; logical_code id; latest consent per purpose) + `PUT /api/v1/users/me/profile` (gazetteer validation → 422 `user.unknown_location`, E.164 phone, single TXN + audit `user.profile_updated`); new `schemas/users.py`; 69 unit + 52 integration tests green (MySQL 8.4 + Redis 7), ruff + mypy clean. |
| 2027-01-01 | F1.8 consent ledger: `GET /api/v1/consents` (latest row per purpose + `audit_ref`) + `POST /api/v1/consents/{purpose}/withdraw` (append-only `consented=0` row, audit `user.consent_withdrawn`, per-purpose `effect`, `consent_sweep` Celery job enqueued on default queue, idempotent re-withdraw, 404 `consent.unknown_purpose`); new `consents` module + `sweep` task; 73 unit + 58 integration tests green (MySQL 8.4 + Redis 7), ruff + mypy clean. |
| 2027-01-01 | F1.9 audit log writer: PII redaction on write (emails/phones masked, PII-key values masked wholesale, §22.4) + global audit-guard middleware (fallback `unaudited.mutation` row for successful unaudited `/api/v1` mutations — Phase 1 DoD "audit row for every mutation" guaranteed structurally); 88 unit + 63 integration tests green (MySQL 8.4 + Redis 7), ruff + mypy clean. |
| 2027-01-01 | F1.10 rate limiting: app-level dependency enforcing arch §23.3 route classes — auth 10/min/IP+email on the three §33.1 marked endpoints (register/login/password-reset), general 300/min per user (per IP when unauthenticated) on all other `/api/v1`; fixed 1-min Redis counters (`rl:`) on the F1.5 primitives; over-limit → 429 `rate_limited` + `Retry-After: 60` (`AppError` gained `headers`); env-tunable limits; 98 unit + 66 integration tests green (MySQL 8.4 + Redis 7), ruff + mypy clean. |
| 2027-01-01 | F1.11 frontend auth screens: React 19 + TS + Vite SPA — register (consent checkboxes + T&C), verify-email, login, forgot/reset password, account settings (profile + password change), active sessions (revoke / logout-all), consent centre (two-step withdraw with consequences); zustand auth store + `RequireAuth` guard; envelope-unwrapping typed client with OpenAPI-generated request types (`scripts/gen-api.mjs`, `pnpm gen:api` — openapi-typescript incompatible with TS7) and hand-maintained §21 response types; full en/ta i18n; dev `/api` proxy for same-origin cookie auth; oxlint + `tsc -b && vite build` clean; manual register→login→me→sessions→consents→withdraw→profile→verify→reset→logout journey verified through the proxy against the compose API. |
| 2027-01-01 | F1.12 negative isolation suite: 20 integration tests (real MySQL 8.4 + Redis 7) — token negatives (wrong/expired/consumed → uniform 404, no oracle; tokens bound to issuing user), login negatives (byte-identical 401 bodies for wrong-password vs unknown-email; lockout 423 on 6th attempt; session-fixation cookie replaced, forged row never created), reset/change negatives, session negatives (missing/garbage/revoked/expired → 401, expired case evicts warm cache to prove DB path), cross-user isolation (foreign session delete → 404, logout-all scoped, profile/consent writes scoped, no 403 oracle), happy-mutations + audit-coverage test asserting rows for all 11 Phase 1 audit actions (gate: audit row for every mutation). Full suite 184 passed; ruff + mypy clean. |
| 2027-01-02 | F2.1 drive domain migrations: `app/db/models/drive.py` (DriveConnection, DriveFolder, DrivePermission, DriveSyncLog) + `alembic/versions/0004_drive_domain.py` applied to compose DB — G-13 `pending` status in `drive_connections.status` ENUM (OAuth pre-auth rows, §9.1/§21.5), `slot_code` varchar(80) NOT NULL, `uq_drive_folders_slot` (connection_id, parent_id, slot_code), DESC sync-log indexes, FK map complete, no FK on Phase-3 `case_id`/`document_id` columns; `drive_documents`/`document_versions` deferred to Phase 3; 12 new integration tests (schema + functional constraint-firing) on real MySQL 8.4. Full suite 196 passed; ruff + mypy clean. |
| 2027-01-02 | F2.2 drive OAuth flow: `app/services/drive_crypto.py` (AES-256-GCM envelope — per-row DEK wrapped by KEK from `NYAYA_DRIVE_TOKEN_KEK` secret; `token_key_version` plumbed for F2.3 rotation; `destroy_tokens` for F2.6), `app/services/google_drive.py` (PKCE S256, authorize URL, scope assertion rejecting full-Drive/extra/missing scopes, id_token claim validation, injectable transport), `app/services/drive_oauth.py` (single-use 256-bit state, Redis `dr:state:*` GETDEL 600s — **G-14** new `dr:` prefix), `app/schemas/drive.py`, `app/modules/drive.py` — `POST /drive/connect` (201, pending row, 409 `drive.already_connected` iff in-flight), `GET /drive/callback` (exchange → scope assert → id_token → userinfo → encrypt → activate/adopt per §9.9 → audit → bootstrap enqueue → 302; codes `drive.state_mismatch` 400 uniform, `drive.scope_creep` 400, `drive.exchange_failed` 502, `drive.invalid_id_token` 400), `GET /drive/accounts` (readiness). `openid` scope added as implementation necessity (`sub` = `google_subject` per §8.3.1); id_token claim-validated only — TLS token endpoint is the trust boundary, no JWKS. 25 unit + 13 mock-Google integration tests (state mismatch/reuse/missing → 400, scope creep → 400 with row left pending, bad code → 502, reconnect adopts existing row, ciphertext ≠ plaintext + decrypts back, bootstrap on `sync` queue, cross-user isolation). Full suite 234 passed; ruff + mypy clean (65 app files). |
| 2027-01-02 | F2.3 drive token key rotation (§9.5): multi-version KEKs — `NYAYA_DRIVE_TOKEN_KEK` (current) + `NYAYA_DRIVE_TOKEN_KEY_VERSION` + archived `NYAYA_DRIVE_TOKEN_KEK_V<n>` (n < current); `drive_crypto.load_keks()/load_kek(version)`, `rewrap_blob` re-wraps the same DEK under the new KEK (token ciphertext + nonce byte-identical, per-row verify before commit); `app/services/drive_rotation.py` `rotate_all_rows` (batch 500, only `active`/`pending` rows with live ciphertext, failed rows untouched, no-progress break); beat job `drive-token-key-rotation` daily 03:15 (idempotent no-op); old single-version guard removed from `decrypt_refresh_token`. 17 unit + 6 integration tests incl. chained v1→v2→v3 and the dump-grep proof that the plaintext refresh token appears nowhere in a full DB dump (hex + text). Full suite 257 passed; ruff + mypy clean (66 app files). |
