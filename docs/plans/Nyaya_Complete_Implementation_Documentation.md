# NYAYA — Complete Implementation Documentation
**From zero to Public Nyaya production launch, with the future Secure Transfer and Private Nyaya expansion**

**Version:** 1.0  
**Date:** 31 December 2026  
**Status:** Working implementation baseline — owner decisions and legal review remain required.

---

## 0. How to use this document

This is the engineering execution document for building Nyaya. It combines the product journey, architecture, repository layout, implementation order, data model domains, API domains, security requirements, test strategy, deployment and launch gates.

### Source-of-truth rule
- The supplied server architecture is the technical baseline for the first release.
- The supplied presentation is the broader product vision for Public Nyaya, Secure Transfer and Private Nyaya.
- The folder structure in this document is the agreed simplified structure for the project. It deliberately separates Public Nyaya, Secure Transfer and Private Nyaya at the product level.
- Build **Public Nyaya first**. Secure Transfer and Private Nyaya folders may contain documentation, interface contracts and future placeholders, but do not build the firm product before the Phase 8 gate.
- The server architecture specifies MySQL 8.4. The presentation mentions PostgreSQL. This document uses **MySQL 8.4** unless the owner formally approves a database change before schema implementation.
- The architecture contains two phase-numbering schemes. This document uses the practical sequence below and calls out the future firm expansion separately.

### Product truth and privacy wording
Original documents are stored in the customer's Google Drive. Nyaya temporarily processes authorised files in isolated encrypted compute. Nyaya still stores selected derived information (for example extracted facts, case memory, workflow, billing and audit records) according to approved retention rules. Never promise that sensitive information never touches Nyaya infrastructure. The correct promise is data minimisation, isolation, encryption, consent enforcement and verified deletion of temporary source copies.

---

# PART I — PRODUCT AND ARCHITECTURE

## 1. Product definition

Nyaya is an AI-assisted legal case-preparation and lawyer collaboration platform. It helps a citizen organise incident evidence, understand the material in their case, create a traceable case summary and find a lawyer. Lawyers can create professional profiles and receive consent-based enquiries. In a later stage, a customer may transfer an approved case package to an isolated Private Nyaya firm environment.

### 1.1 Product components

| Component | Purpose | Delivery |
|---|---|---|
| Public Nyaya | Citizen case intake, Drive connection, evidence organisation, AI analysis, reports, lawyer discovery and payments | First release |
| Customer Google Drive | Customer-owned permanent storage for original evidence and generated reports | First release dependency |
| Secure Transfer Gateway | Consent-based, verifiable, expiring transfer from Public Nyaya to a firm | Later phase |
| Private Nyaya | Isolated firm/lawyer environment for case review, private AI/RAG, drafting and collaboration | Later phase |

### 1.2 First-release roles
1. Citizen/customer.
2. Lawyer.
3. Nyaya administrator / support / verification / finance roles.
4. Background worker and system services.

### 1.3 First-release capabilities
- Registration, email verification, login, sessions, profiles and consent ledger.
- Google Drive OAuth, folder bootstrap, metadata sync, upload assistance and disconnect.
- Case creation, case number, category, court, parties, evidence inventory, timeline and progress.
- Document extraction, OCR, metadata and fact extraction, source citations, summaries and case chat.
- Report generation and export to customer Drive.
- Lawyer onboarding, manual verification, practice areas, locations, discovery and enquiries.
- Payments, subscriptions, invoices, refunds, notifications and admin.
- Security, privacy, audit, backup, monitoring and operational readiness.

## 2. Agreed project folder structure

Use this as the top-level product structure. Keep the first release focused on `public-nyaya`. The future folders are architectural boundaries, not permission to start building all components immediately.

```text
nyaya-platform/
├── public-nyaya/
│   ├── frontend/
│   │   ├── src/
│   │   │   ├── app/                 # routing, providers, layouts
│   │   │   ├── features/            # auth, drive, cases, documents, ai, lawyers, payments
│   │   │   ├── components/          # reusable UI
│   │   │   ├── hooks/
│   │   │   ├── lib/                 # API client, auth, utilities
│   │   │   ├── i18n/
│   │   │   └── styles/
│   │   ├── tests/
│   │   ├── public/
│   │   ├── package.json
│   │   └── Dockerfile
│   └── backend/
│       ├── app/
│       │   ├── main.py
│       │   ├── core/                # config, security, errors, logging, audit, rate limits
│       │   ├── db/
│       │   │   ├── models/
│       │   │   └── migrations/
│       │   ├── modules/             # auth, users, drive, cases, documents, ai, lawyers...
│       │   ├── integrations/        # Google Drive, email, payment, model provider
│       │   ├── workers/             # Celery tasks
│       │   └── schemas/
│       ├── tests/
│       │   ├── unit/
│       │   ├── integration/
│       │   ├── security/
│       │   └── eval/
│       ├── pyproject.toml
│       └── Dockerfile
├── secure-transfer/
│   ├── contracts/                   # manifest, consent, receipt and transfer schemas
│   ├── gateway/                     # implement only in later transfer phase
│   ├── docs/                        # threat model, protocol and operating guide
│   └── tests/
├── private-nyaya/
│   ├── frontend/                    # firm/lawyer workspace — later phase
│   ├── backend/                     # firm API and private AI services — later phase
│   ├── infrastructure/              # isolated firm deployment — later phase
│   ├── docs/
│   └── tests/
├── shared/
│   ├── contracts/                   # versioned cross-component schemas
│   ├── types/
│   ├── config/
│   └── docs/
├── infrastructure/
│   ├── docker/
│   ├── github-actions/
│   ├── monitoring/
│   ├── scripts/
│   └── environments/
├── docs/
│   ├── product/
│   ├── architecture/
│   ├── api/
│   ├── database/
│   ├── security-privacy/
│   ├── decisions/                   # ADRs and owner decision register
│   └── runbooks/
├── scripts/
├── .github/
├── .env.example
├── docker-compose.yml
└── README.md
```

### 2.1 Folder ownership rules
- `public-nyaya/frontend`: citizen and lawyer web experience for the first release.
- `public-nyaya/backend`: the Public Nyaya modular monolith, API, database models, integrations and workers.
- `secure-transfer`: protocol definitions and later gateway implementation. During Public Nyaya launch, only define future-compatible contracts if needed.
- `private-nyaya`: future isolated firm product. Do not connect it to the public database as a shared tenant.
- `shared`: versioned contracts and genuinely reusable types only. Do not put business logic here just to avoid choosing an owner.
- `infrastructure`: reproducible local, staging and production operations.
- `docs`: approved requirements, ADRs, runbooks, legal/privacy register and implementation records.

## 3. Technology stack

| Area | Agreed baseline |
|---|---|
| Frontend | React 19, TypeScript, Vite |
| UI | Tailwind CSS, shadcn/ui |
| Routing/state | React Router, TanStack Query, Zustand |
| Internationalisation | i18next; begin with English and Tamil; keep French-ready structure only if confirmed |
| Backend | Python 3.12, FastAPI, Pydantic v2 |
| ORM/migrations | SQLAlchemy 2.0, Alembic |
| Database | MySQL 8.4 |
| Cache/queue | Redis 7, Celery 5 |
| Auth | Argon2id, secure session cookies, Redis session store, TOTP MFA for administrators |
| Drive | Google OAuth 2.0 and Google Drive API |
| PDF/OCR | PyMuPDF, PaddleOCR, Tesseract fallback |
| Media | ffmpeg and approved speech-to-text provider |
| AI | OpenAI-compatible model API behind a `ModelProvider` interface |
| Tests | pytest, Testcontainers, Playwright, k6 |
| Operations | Docker, GitHub Actions, Prometheus, Grafana, Sentry, encrypted backups |

**Do not mix MySQL and PostgreSQL.** Resolve the presentation/architecture discrepancy before the first production schema is written. This plan uses MySQL.

## 4. Architecture rules

1. Start with a modular monolith for Public Nyaya; do not create unnecessary microservices.
2. MySQL is the durable source of truth. Redis is for cache, rate limits, sessions and queue support.
3. Original customer files remain in Drive. Process temporary copies in isolated storage such as tmpfs and wipe them after the job.
4. Store Drive file/folder IDs and metadata, not permanent copies of customer originals.
5. Keep derived case information, extracted facts, AI memory, job state, billing and audit records according to an approved retention policy.
6. Consent must be checked in the API and again inside background workers before processing/model calls.
7. Enforce case ownership and role access in backend queries and service methods.
8. AI facts and report claims must carry source-document and page/segment citations.
9. Model calls must be behind a provider abstraction so the model endpoint can be changed without rewriting business logic.
10. Never train or fine-tune models on client case data unless a separate explicit legal and product approval changes this principle.

---

# PART II — IMPLEMENTATION PHASES

## 5. Phase 0 — Project setup and architecture freeze

**Goal:** establish the repository, development environment, CI/CD, staging environment and owner decisions before feature development.

### Tasks
1. Create the GitHub repository and agreed folder structure.
2. Protect `main`; create short-lived feature branches and PR review rules.
3. Create `README.md`, `.env.example`, contribution guide and coding standards.
4. Set up Docker Compose for API, frontend, MySQL, Redis and worker.
5. Create FastAPI health endpoint and React application shell.
6. Create Alembic baseline migration.
7. Configure linting, formatting, type checking and test commands.
8. Add GitHub Actions for CI and staging deployment.
9. Add logging, Sentry and Prometheus/Grafana baseline.
10. Create vendor register for Google, email, payment gateway and model endpoint.
11. Confirm model license, endpoint capacity, cost, latency and data-processing terms.
12. Obtain legal advice on DPDP Act scope, consent, retention, grievance and cross-border handling.

### Deliverables
- Repository and folder structure.
- Running local Docker environment.
- Staging deployment.
- CI pipeline.
- Health and version endpoints.
- Architecture Decision Records (ADRs).
- Signed decision register and risk register.

### Acceptance criteria
- A developer can clone the repository and run the system locally from documented steps.
- CI passes on a clean commit.
- Staging health endpoint is green.
- Secrets are not committed.
- Model and privacy blockers have documented decisions or named owners and due dates.

## 6. Phase 1 — Identity, profiles and consent

**Goal:** users can safely register and manage identity and permissions.

### Backend
- User registration and email verification.
- Login/logout, password reset and password change.
- Argon2id password hashing.
- Session creation, listing, revocation and logout-all.
- Citizen/lawyer role model and profile CRUD.
- Versioned terms and append-only consent ledger.
- Audit-log writer and email templates.

### Frontend
- Registration, login, verify-email and reset-password screens.
- Profile and account settings.
- Active sessions and logout-all.
- Consent centre with grant/withdraw controls and clear consequences.
- Admin login shell with mandatory MFA.

### Database domains
- `users`
- `user_profiles`
- `user_roles`
- `user_sessions`
- `auth_identities`
- `email_verifications`
- `user_consents`
- `audit_logs`
- `system_settings`

### APIs
- `/api/v1/auth/register`
- `/api/v1/auth/verify-email`
- `/api/v1/auth/login`
- `/api/v1/auth/logout`
- `/api/v1/auth/password-reset`
- `/api/v1/users/me`
- `/api/v1/users/me/sessions`
- `/api/v1/users/me/consents`

### Tests and exit gate
- Password hashing and token expiry/reuse tests.
- Auth rate-limit, CSRF, session fixation and session-isolation tests.
- Full registration → verify → login → profile → consent journey.
- Every consent and profile mutation produces an audit event.
- Cross-user session access is denied.

## 7. Phase 2 — Google Drive integration

**Goal:** connect the user's Drive and establish Nyaya's Drive-first storage workflow.

### Backend
1. Implement OAuth 2.0 state and PKCE.
2. Request the minimum approved scope; validate granted scope on callback.
3. Encrypt refresh tokens at rest using envelope encryption and managed keys.
4. Create Drive connection records and account status.
5. Create root `LegalLib` folder and standard subfolders through an idempotent worker.
6. Implement metadata sync, version tracking and deletion detection.
7. Implement reconnect, resync and disconnect/revocation.
8. Add Drive API retries, backoff, quota management and circuit breaker.

### Frontend
- Connect Google Drive explainer and OAuth start.
- Connected account/status screen.
- Last sync and resync action.
- Reconnect/error banners.
- Browse-only document inventory view.

### Database domains
- `drive_connections`
- `drive_folders`
- `drive_documents`
- `document_versions`
- `drive_permissions`
- `drive_sync_logs`

### Security
- Nyaya never requests or stores a Google password.
- Tokens are encrypted; plaintext tokens must not appear in logs or database dumps.
- OAuth state is single-use and expires.
- Disconnect destroys local credentials and attempts provider revocation.
- Upload credentials are short-lived and folder-scoped.

### Exit gate
- Connect → folder bootstrap → sync → disconnect → token destruction → reconnect succeeds.
- Bootstrap recovers from partial Drive outages.
- Zero-storage audit confirms original document bytes are not left on persistent Nyaya disks.

## 8. Phase 3 — Case management and evidence organisation

**Goal:** citizens can create cases and organise source evidence in Drive.

### Backend
1. Case creation transaction and immutable case-number generator.
2. Category/division tree and court registry.
3. Seed states, districts, cities and localities.
4. Create case Drive folder and document-slot structure.
5. Create upload credential endpoint; browser uploads directly to Drive.
6. Verify Drive file and persist document metadata on import-complete.
7. Implement case dashboard and overview.
8. Implement timeline events: system, manual and user-verified.
9. Implement case progress/playbook and missing-document register.
10. Implement consent export, deletion request and derived-data purge workflow.

### Frontend
- Case creation wizard.
- Case dashboard and case overview.
- Case tabs: documents, timeline, progress, missing documents and privacy.
- Category/division and court pickers.
- Upload progress and document status.
- Account export and deletion screens.

### Database domains
- `cases`
- `case_events`
- `case_number_sequences`
- `case_status_history`
- `case_parties`
- `case_playbook_state`
- `case_pending_actions`
- `case_documents` / Drive document associations
- court registry and gazetteer tables

### Case number
The architecture proposes a format similar to `91-SS-D-YYMMDD-CCCC-NAME` and records unresolved decisions around division-code width, timezone, sequence scope and name normalisation. **Do not hard-code a final format until the owner signs CD-1 to CD-5.** Once assigned, a case number must be immutable.

### Exit gate
- Citizen creates a case and receives the case number.
- Drive case folder is created.
- Citizen uploads several test documents directly to Drive and sees metadata in Nyaya.
- Timeline and progress update.
- User A cannot read, modify or delete User B's case.
- Deletion and Drive cleanup workflow is tested end-to-end.

## 9. Phase 4 — AI processing and case intelligence

**Goal:** transform documents into structured, source-traceable case knowledge.

### Processing pipeline
1. Worker receives an authorised document job.
2. Re-check user consent and case ownership.
3. Fetch the source file from Drive into isolated temporary compute.
4. Extract native PDF text using PyMuPDF.
5. Run OCR on scanned pages using PaddleOCR; use Tesseract fallback where appropriate.
6. Extract supported office/media content; use ffmpeg and approved STT for audio/video.
7. Normalise text and preserve page/segment coordinates.
8. Chunk extracted content with a versioned chunking strategy.
9. Classify document and extract metadata.
10. Extract facts, dates, parties, amounts, events and references.
11. Attach source document/page/segment citations and confidence.
12. Detect conflicting facts and flag items needing human review.
13. Generate case chronology and summary drafts.
14. Persist approved derived data and AI-call/cost ledger.
15. Wipe temporary source files and verify cleanup.

### AI services
- Document classification.
- Metadata extraction.
- Fact extraction.
- Timeline generation.
- Case summary generation.
- Missing-evidence suggestions.
- Case chat and historical conversation recall.
- Report assembly.

### Frontend
- Processing progress and failure states.
- Document analysis with page citations.
- Fact list with confidence and review status.
- Timeline and summary views.
- Chat with inline citations and clear AI limitations.
- Report preview and purchase state.

### Database domains
- `ai_jobs`
- `ai_tasks`
- `ai_calls`
- `extraction_runs`
- `document_chunks`
- `document_analysis`
- `extracted_metadata`
- `facts`
- `fact_sources`
- `fact_conflicts`
- `fact_corrections`
- `ai_summaries`
- `conversation_sessions`
- `conversation_messages`
- `processing_history`
- `reports`
- `report_versions`

### Required safeguards
- Model provider abstraction.
- Structured outputs and schema validation.
- Prompt-injection defence: documents are untrusted input, not instructions.
- Citation gate: unsupported claims are rejected or marked.
- Confidence scoring and human-review flags.
- Retry, lease, requeue and idempotency for jobs.
- Per-case usage and cost accounting.
- No client-data fine-tuning by default.

### Evaluation and exit gate
- Build a versioned golden set (architecture proposes 50 queries × 4 languages).
- Benchmark Tamil OCR on a representative labelled corpus; architecture proposes ≥90% as a target, to be validated against the agreed metric and corpus.
- Every report fact must resolve to a source document and page/segment.
- Worker crash/restart does not corrupt or duplicate case state.
- Consent withdrawal stops queued jobs and prevents future model calls.
- Mixed native PDF, scanned Tamil PDF and image test case completes end-to-end.

## 10. Phase 5 — Lawyer marketplace

**Goal:** lawyers can onboard and citizens can discover and contact them.

### Backend
- Lawyer onboarding and profile.
- Qualifications and document references.
- Practice areas and primary specialisation.
- Practice locations linked to gazetteer.
- Manual bar verification queue and admin decisions.
- Discovery scoring using distance, specialisation, rating and recency.
- Versioned recommendation weights and impression/event logs.
- Enquiry create/respond/decline flow with consent snapshot.
- Premium status lifecycle model.

### Frontend
- Lawyer dashboard.
- Profile, qualification, practice area and location editors.
- Verification status and document submission.
- Citizen lawyer search with filters and location.
- Separate Premium and Recommended sections with honest labels.
- Enquiry composer and lawyer inbox.

### Database domains
- `lawyers`
- `lawyer_profiles`
- `lawyer_qualifications`
- `lawyer_practice_areas`
- `lawyer_locations`
- `lawyer_verification`
- `lawyer_subscriptions`
- `lawyer_payments`
- `lawyer_recommendations`
- `lawyer_enquiries`

### Product rules
- Recommended ranking is merit-based.
- Premium is a paid status/placement and must be clearly labelled; it must not be disguised as merit ranking.
- Manual lawyer verification is the launch default until automated verification is approved.
- Launch access is contact/enquiry-only unless the owner separately approves case sharing.
- Every enquiry requires a consent snapshot.

### Exit gate
- Lawyer registers, completes profile and submits verification.
- Admin approves or rejects with an audit record.
- Verified lawyer appears in relevant discovery.
- Citizen sends a consented enquiry and lawyer responds.
- Lawyer cannot access another lawyer's private data.

## 11. Phase 6 — Payments, subscriptions and notifications

**Goal:** charge for reports and premium services safely.

### Backend
- Pricing plans and quotation calculation.
- Payment intent/order creation.
- Gateway webhook signature verification.
- Idempotent payment event processing.
- Atomic entitlement grant after confirmed payment.
- Invoices and payment history.
- Refund workflow with role checks and audit.
- Lawyer premium subscription lifecycle and expiry sweep.
- In-app notification centre and email delivery.
- Reminder jobs for relevant events.

### Frontend
- Price/quotation breakdown.
- Checkout and payment result.
- Payment history and invoices.
- Report entitlement status.
- Lawyer premium subscription and renewal.
- Notification bell and notification list.

### Database domains
- `pricing_plans`
- `payments`
- `invoices`
- `refunds`
- `subscriptions`
- `usage_ledger`
- `notifications`

### Security and exit gate
- Verify webhook HMAC/signature.
- Enforce unique gateway event ID and idempotent handling.
- Never grant access based only on frontend redirect.
- Replayed/out-of-order webhook does not double-grant.
- Refund is permission-gated, audited and reverses the correct entitlement.
- Full sandbox purchase → entitlement → report access → refund test passes.

**Decision:** architecture assumes Razorpay for India. Confirm gateway, pricing and launch geography before enabling live payments.

## 12. Phase 7 — Reports, admin and analytics

**Goal:** finish the core report experience and provide safe operational administration.

### Reports
- Render report from accepted/traceable knowledge.
- Include source citations and page references.
- Include senior-review annotation only when that service is purchased and completed.
- Render PDF in temporary storage with time-limited signed access.
- Save generated report to the customer's Drive.
- Track report version and generation metadata, not a permanent uncontrolled copy.

### Admin
- User management.
- Lawyer management and verification.
- Category/division and court registry.
- Premium and subscription management.
- Payment/refund/dispute explorer.
- Pricing and system settings.
- Recommendation weights and visibility.
- Support tickets and complaints.
- Notifications and operational queues.
- Audit explorer.
- Analytics snapshots and dashboards.

### Security
- Mandatory admin MFA.
- Step-up authentication for sensitive mutations.
- Role matrix enforced server-side.
- Every admin mutation audited.
- PII redacted from analytics.
- Audit explorer usage is itself audited.

### Exit gate
- Report claims have working source citations.
- Admin role matrix passes automated tests.
- Analytics reconcile to source tables.
- All admin actions have actor/action/time audit details.
- Expired temporary report artifacts are removed.

## 13. Phase 8 — Security hardening and Public Nyaya launch

**Goal:** prove security, resilience, performance and operational readiness.

### Required work
1. Threat-model review across identity, Drive, documents, AI, payments, admin and data deletion.
2. Independent security review/penetration testing.
3. DPDP/privacy legal review and closure of required actions.
4. Consent export, withdrawal and deletion tests.
5. Zero-storage audit and temporary-file lifecycle audit.
6. Google Drive revocation and OAuth key-rotation drill.
7. Database and key-material backup/restore drill.
8. API, worker and database failure/chaos tests.
9. Load and soak testing with k6.
10. Query/index review and queue capacity tuning.
11. Alerting, SLOs, dashboards and incident runbooks.
12. WCAG/accessibility review and mobile QA.
13. Production OAuth, email and payment credentials configured securely.
14. Launch checklist signed by engineering, product and legal owners.

### Launch acceptance
- No known critical security vulnerabilities.
- Full regression suite passes twice consecutively.
- Performance targets agreed and met under the defined load profile.
- Restore drill meets the approved recovery time and recovery point targets.
- Consent, deletion, audit and Drive revocation work in production-like staging.
- On-call, incident, rollback and support procedures are ready.

---

# PART III — FUTURE SECURE TRANSFER AND PRIVATE NYAYA

## 14. Post-launch Phase 9 — Secure Transfer Gateway

Do not implement this as a launch dependency. Begin only after Public Nyaya is stable and the owner approves the firm expansion.

### Secure transfer flow
1. Citizen selects the case and intended firm/lawyer.
2. Nyaya explains exactly what information will be transferred.
3. Citizen gives explicit, recorded and revocable transfer consent.
4. Public Nyaya creates a versioned manifest listing documents, metadata, derived facts and permitted artifacts.
5. Transfer service verifies user, case ownership, destination firm and manifest integrity.
6. Create a one-time, expiring transfer credential/key.
7. Encrypt the approved transfer package for the destination.
8. Destination Private Nyaya verifies credential, destination identity, manifest signature and integrity.
9. Destination imports the package into its isolated storage.
10. Destination issues a signed receipt.
11. Public Nyaya records receipt and transfer audit event.
12. Temporary transfer payload is purged according to the approved lifecycle.
13. Citizen can see transfer status and revoke future access where technically possible.

### Required safeguards
- No transfer without explicit consent.
- One-time, short-lived credentials.
- Destination binding and replay protection.
- Signed manifest and receipt.
- Encryption in transit and at rest.
- Transfer audit events and failure recovery.
- No implicit continuing access to the citizen's Drive.
- Clear revocation limitations after the recipient has lawfully received a copy.

## 15. Post-launch Phase 10 — Private Nyaya firm environment

Private Nyaya should be a separate isolated deployment per firm, using the same codebase where appropriate but separate infrastructure, storage, model configuration and firm data boundary.

### Features
- Firm onboarding and firm administrator controls.
- Firm users, roles and access policies.
- Incoming transfer inbox and verification.
- Firm-owned storage adapter.
- Case workspace and evidence viewer.
- Document search and private RAG.
- Lawyer AI assistant for research over permitted firm material.
- Drafting and document generation.
- Lawyer review/approval workflow.
- Matter collaboration and internal notes.
- Firm billing and usage controls.
- Immutable audit and retention administration.

### Firm isolation rules
- Do not place multiple firms' confidential matter data in one shared tenant database if the approved architecture requires separate deployments.
- Separate database, object/file storage, secrets and model configuration per firm.
- No Public Nyaya access to a firm's private data except through explicitly approved and audited interfaces.
- Firm lawyers remain responsible for reviewing AI outputs and legal advice.
- No model training on confidential firm data by default.

### Exit gate
- Firm can be provisioned independently.
- Case transfer can be verified end-to-end.
- Cross-firm isolation tests pass.
- Private AI retrieves only permitted firm material.
- Lawyer approval and audit workflows work.
- Firm data deletion/retention and backup/restore are verified.

---

# PART IV — DATA, API AND ENGINEERING STANDARDS

## 16. Database implementation order

Create migrations in dependency order; do not build every table at once.

| Order | Domain | Core records |
|---|---|---|
| 1 | Platform | system settings, audit logs |
| 2 | Identity | users, profiles, roles, sessions, auth identities, email verification, consents |
| 3 | Location | states, districts, cities, localities |
| 4 | Drive | connections, folders, documents, versions, permissions, sync logs |
| 5 | Case | cases, case parties, events, sequences, status history, playbook and pending actions |
| 6 | Court/category | categories, divisions, courts, court levels, bench types |
| 7 | AI/extraction | jobs, tasks, calls, extraction runs, chunks, metadata, facts, fact sources, conflicts, corrections |
| 8 | Conversation/report | conversation sessions/messages, summaries, reports, report versions |
| 9 | Lawyer | lawyers, profiles, qualifications, practice areas, locations, verification, recommendations, enquiries |
| 10 | Commerce | pricing plans, payments, invoices, refunds, subscriptions, usage ledger |
| 11 | Operations | notifications, support tickets, analytics snapshots |
| 12 | Firm stage | separate firm schema/deployment only after approval |

### Database rules
- Use Alembic for all schema changes.
- Add indexes based on measured access paths.
- Use foreign keys and unique constraints for invariants.
- Keep case numbers immutable.
- Use idempotency keys for payment events and background jobs.
- Use UTC timestamps internally and explicit local timezone conversion at UI boundaries.
- Do not store raw document bytes in MySQL.
- Use synthetic data in development; never copy production PII into development.

## 17. API implementation order

Use `/api/v1` and consistent response/error formats. Generate the frontend API client from OpenAPI.

| Domain | Example route group |
|---|---|
| Auth | `/auth/*` |
| Users | `/users/me`, `/users/me/sessions`, `/users/me/consents` |
| Cases | `/cases/*` |
| Categories | `/categories/*` |
| Courts | `/courts/*` |
| Drive | `/drive/*` |
| Documents | `/documents/*` |
| AI jobs/analysis | `/ai/*`, `/jobs/*` |
| Conversations | `/conversations/*` |
| Lawyers | `/lawyers/*` |
| Recommendations | `/recommendations/*` |
| Payments | `/payments/*` |
| Subscriptions | `/subscriptions/*` |
| Notifications | `/notifications/*` |
| Admin | `/admin/*` |

### API rules
- Validate request/response data with Pydantic.
- Authorise every resource server-side.
- Use cursor pagination for large collections.
- Rate-limit login, password reset, chat, enquiry and payment endpoints.
- Return stable error codes, not stack traces.
- Use idempotency keys for non-repeatable operations.
- Keep OpenAPI changes backward-compatible after launch unless a version change is approved.
- Do not expose Drive OAuth tokens or raw internal provider errors.

## 18. Background worker design

Use Celery queues with explicit ownership and retry rules.

| Queue | Responsibilities |
|---|---|
| `default` | general asynchronous tasks and notifications |
| `sync` | Drive bootstrap, metadata sync, revocation and reconciliation |
| `extract` | file fetch to tmpfs, parsing, OCR, transcription and cleanup |
| `ai` | classification, facts, summaries, chat and report intelligence |
| `reports` | PDF assembly, export to Drive and expiry cleanup |
| `ops` | scheduled sweeps, reconciliation, backups/health checks where appropriate |

Every job must define: idempotency key, owner/case context, consent check, status transitions, retry policy, timeout, cleanup hook, audit event and metrics.

## 19. Frontend implementation sequence

1. Shared application shell, theme, responsive layout and error/loading states.
2. Authentication and consent.
3. Drive connection and sync status.
4. Case wizard and case dashboard.
5. Document upload and inventory.
6. Timeline, progress and missing-documents screens.
7. AI analysis and citations.
8. Case chat.
9. Report preview and checkout.
10. Lawyer discovery and enquiry.
11. Lawyer portal.
12. Notifications and account settings.
13. Admin console.
14. Accessibility, mobile and degraded-network polish.

---

# PART V — SECURITY, TESTING AND OPERATIONS

## 20. Security and privacy baseline

### Identity and access
- Argon2id password hashing.
- Secure, HttpOnly, SameSite cookies.
- CSRF protection and rate limits.
- Mandatory admin MFA.
- Server-side RBAC and resource ownership predicates.
- Session revocation and audit logging.

### Google Drive
- Minimum viable OAuth scope.
- Encrypted refresh tokens.
- No Google passwords.
- Short-lived folder-scoped upload credentials.
- Revocation handling and sync failure visibility.

### File and AI processing
- Isolated per-job/per-case temporary processing.
- File type, size and malware/content validation appropriate to the upload pipeline.
- Prompt-injection defence.
- Source citations and confidence labels.
- Temporary file wipe and audit.
- Consent check before each model processing action.

### Data governance
- Document retention matrix by data class.
- User export and deletion process.
- Derived-data purge workflow.
- Audit and billing retention rules.
- Incident/breach response process.
- DPDP legal review and grievance process.
- Vendor data-processing and model terms review.

## 21. Testing strategy

| Test type | What it verifies | Run timing |
|---|---|---|
| Unit | business rules, validators, scoring, case-number logic, payment idempotency | every PR |
| Integration | MySQL/Redis/Drive/payment/model adapters and worker workflows | every PR / staging |
| Security | ownership, RBAC, CSRF, auth, token leakage, prompt injection, tenant isolation | every PR and release |
| E2E | citizen, lawyer and admin journeys using Playwright | PR smoke + nightly |
| AI evaluation | extraction accuracy, citation traceability, language quality, hallucination resistance | every model/prompt change |
| Load/soak | API latency, queue depth, concurrent chat/search/upload workflows | before launch |
| Recovery drills | backup restore, key rotation, Drive revocation, worker crash | before launch and periodically |

### Minimum release journeys
- Citizen: register → verify → connect Drive → create case → upload → process → review citations → pay → obtain report → find lawyer → send enquiry.
- Lawyer: register → profile → submit proof → admin verification → discovery listing → enquiry response → premium lifecycle.
- Admin: login with MFA → verify lawyer → manage user/payment → issue refund → update configuration → inspect audit.

## 22. Observability and operations
- Structured application logs with PII redaction.
- Metrics: API latency/error rate, worker queue depth, job age/failure, Drive API quota/errors, AI latency/cost, payment webhook failures, storage cleanup.
- Sentry for exception tracking.
- Prometheus/Grafana dashboards and alerts.
- Daily backup monitoring and periodic restore drills.
- Incident, rollback, secrets rotation, data deletion and vendor outage runbooks.
- No secrets, access tokens, document contents or sensitive prompt payloads in logs.

## 23. Deployment environments

### Local
- Docker Compose.
- Synthetic seed data only.
- Local secrets via ignored `.env`.
- Mock adapters for Google, payment and email where feasible.

### Staging
- Separate database, Redis, Drive OAuth test configuration and payment sandbox.
- Synthetic data only.
- Same deployment topology as production where practical.
- Full E2E and security smoke suite.

### Production
- TLS everywhere.
- Managed secrets and encryption keys.
- Restricted network and service accounts.
- Encrypted offsite backups.
- Alerting and on-call.
- Controlled migrations and rollback plan.
- Production Google OAuth and payment credentials only after approval.

---

# PART VI — PROJECT MANAGEMENT AND RELEASE CONTROL

## 24. Milestones

| Milestone | Demonstrable result |
|---|---|
| M0 | Repository, local environment and CI |
| M1 | Secure registration, login and consent |
| M2 | Google Drive connected and folder tree created |
| M3 | Case creation, case number and upload |
| M4 | Inventory, timeline and progress |
| M5 | AI extraction, citations and summary |
| M6 | Case chat and report generation |
| M7 | Lawyer onboarding, verification and enquiry |
| M8 | Payment, invoice, refund and notifications |
| M9 | Admin, analytics and production security |
| M10 | Public Nyaya production launch |
| M11 | Secure Transfer pilot |
| M12 | Private Nyaya firm deployment |

## 25. Owner decision register — resolve before the relevant phase

| Decision | Working recommendation | Needed by |
|---|---|---|
| Database conflict | MySQL 8.4 per server architecture | Before Phase 1 schema |
| AI endpoint | Confirm licensed endpoint capacity/terms; preserve OpenAI-compatible abstraction | Phase 0 / before Phase 4 |
| Legal scope | Counsel confirms DPDP and any cross-border obligations | Phase 0 / pre-launch |
| Drive scope | Start with minimum approved scope, likely `drive.file` if it supports required workflows | Phase 0–2 |
| Case-number format | Sign prefix, division width, timezone, sequence scope and name normalisation | Before Phase 3 |
| Payment gateway | Razorpay assumed for India; confirm merchant onboarding and fees | Before Phase 6 |
| Launch geography | Resolve Chennai/India vs France launch inconsistency | Before localisation and launch |
| Lawyer pricing | Approve actual premium price and billing period | Before Phase 6 |
| Lawyer access | Contact/enquiry-only recommended for launch; no shared case view by default | Before Phase 5 |
| Lawyer verification | Manual admin review recommended at launch | Before Phase 5 |
| Premium ranking | Keep Recommended merit-based; Premium visibly labelled | Before Phase 5 |
| Retention | Approve retention of extracted text and derived memory; implement deletion/purge | Before Phase 4 |
| Notification channels | In-app + email first; SMS/WhatsApp later | Before Phase 6 |
| Admin MFA | TOTP mandatory working default | Phase 1 / Phase 6 |
| Firm tenancy | Separate firm deployment and storage boundary | Before Private Nyaya |

## 26. Risks and mitigations

| Risk | Mitigation |
|---|---|
| Model capacity, latency or cost | ModelProvider abstraction, queue backpressure, usage ledger, fallback model/API |
| Model license or data terms | Legal/vendor review before Phase 4 |
| Tamil OCR quality | Benchmark, dual OCR engines, review flags and approved fallback |
| DPDP/cross-border scope | Counsel review, consent ledger, minimisation, deletion and export |
| Empty lawyer directory | Recruit and verify initial lawyers before discovery launch |
| Prompt injection in evidence | Untrusted-input handling, output screening, citation gate and adversarial tests |
| Payment webhook failures | HMAC verification, idempotency, reconciliation and manual requeue |
| Drive quota/outage | Batching, retry/backoff, circuit breaker and visible sync status |
| Temporary file leakage | tmpfs, lifecycle enforcement, zero-storage audit |
| Scope creep | Phase gates and owner approval for new scope |
| Small team/key-person risk | ADRs, runbooks, code review and pairing on Drive/AI/payments |

## 27. Definition of Done for every feature

A feature is not complete until:
- Acceptance criteria are demonstrated.
- API validation and authorisation are implemented.
- Database migration and rollback strategy exist where needed.
- Unit and integration tests pass.
- Relevant E2E and security tests pass.
- Loading, empty, error and retry states exist in the UI.
- Logs and metrics are available without exposing sensitive data.
- Documentation and API client are updated.
- Audit events are present for sensitive actions.
- Product owner signs off.

## 28. First 10 working days — practical start checklist

| Day | Work |
|---|---|
| 1 | Confirm scope, owners, unresolved decisions and repository access |
| 2 | Create agreed monorepo structure, branch protection and README |
| 3 | Set up Docker Compose: FastAPI, React, MySQL and Redis |
| 4 | Add Alembic, health/version endpoints and configuration management |
| 5 | Add CI lint/typecheck/unit-test/build pipeline |
| 6 | Add logging, Sentry, Prometheus/Grafana baseline |
| 7 | Implement initial user/auth domain skeleton and test fixtures |
| 8 | Implement email verification adapter and session foundation |
| 9 | Implement consent ledger and audit writer |
| 10 | Demo local + staging foundation; review Phase 0 gate and begin Phase 1 |

## 29. Recommended team responsibilities

| Role | Main responsibility |
|---|---|
| Product owner/founder | scope, pricing, market, legal/vendor decisions and phase sign-off |
| Tech lead/backend | architecture, API, database, security, CI and integration quality |
| Frontend engineer | Public Nyaya citizen/lawyer UI, admin UI and accessibility |
| AI/document engineer | extraction, OCR, model integration, evaluation and citations |
| DevOps/security support | environments, secrets, monitoring, backup/restore and security review |
| Legal/privacy counsel | DPDP, terms, consent, retention, grievance and cross-border review |

A small team can combine roles, but ownership must still be explicit.

## 30. Final release checklist

### Product
- Citizen and lawyer journeys work.
- Drive connection and document organisation work.
- AI output has traceable citations and review flags.
- Report purchase and delivery work.
- Lawyer discovery and enquiry work.
- Admin operations work.

### Security/privacy
- RBAC and ownership isolation pass.
- Consent and withdrawal pass.
- Drive revocation pass.
- Temporary file cleanup and zero-storage audit pass.
- Backup and restore pass.
- Legal/privacy approval recorded.
- No critical vulnerabilities.

### Operations
- Monitoring and alerting active.
- Runbooks rehearsed.
- Support/grievance process published.
- Production secrets and keys managed.
- Rollback plan tested.
- On-call owner assigned.

### Launch decision
Launch only after product, engineering, security and legal owners sign the gate. If the full marketplace is not ready, a smaller citizen-core launch may be considered only through explicit scope approval; do not silently ship incomplete payment, privacy or security controls.

---

## Appendix A — Crosswalk to the supplied presentation roadmap

| Presentation workstream | This implementation plan |
|---|---|
| P1 Requirements, Drive scope and architecture | Phase 0 |
| P2 Public Nyaya UI and Google OAuth | Phase 0–2 |
| P3 Drive folder management and inventory scanner | Phase 2–3 |
| P4 Pricing quotation and pay-before-process | Phase 6, with quotation groundwork in Phase 3/6 |
| P5 AI interview and temporary processing | Phase 4 |
| P6 AI summary and Drive report export | Phase 4 and Phase 7 |
| P7 Lawyer recommendation and Secure Transfer | Lawyer discovery in Phase 5; Secure Transfer post-launch |
| P8 Private Nyaya server and lawyer dashboard | Private Nyaya post-launch |
| P9 Gmail/Outlook integration and sync | Optional later extension, not first-release critical path |
| P10 Security testing, audit and launch | Phase 8 |

## Appendix B — Documents to maintain during implementation

1. Product requirements and acceptance criteria.
2. Architecture overview and deployment diagrams.
3. ADRs for database, OAuth scope, model provider, storage, tenancy and payments.
4. Database ERD and migration notes.
5. OpenAPI specification and API conventions.
6. Data inventory, retention schedule and deletion matrix.
7. Threat model and security test report.
8. AI evaluation corpus, metrics and release reports.
9. Vendor register and data-processing terms.
10. Incident, backup, restore, rollback and support runbooks.
11. Phase demo notes and sign-off records.
12. Release checklist and post-launch review.

**End of implementation document.**
