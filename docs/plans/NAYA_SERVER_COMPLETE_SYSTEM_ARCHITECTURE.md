# NAYA SERVER — Complete System Architecture, Technical Design & Implementation Roadmap

**Project:** Nyaya / LegalLib — AI legal case-preparation platform (brands: **NYAYALIB** India / **LEGALLIB** France; citizen product line: *junior*)
**Deliverable status:** ANALYSIS & ARCHITECTURE BLUEPRINT ONLY — read-only. **No code, database, configuration, infrastructure, service, or model change was made or is requested by this document.**
**Edition:** 2 — **Final Architecture Review & Development Blueprint** (2026-12-30). Adds: final review findings (§31), the standardized case-number implementation specification (§32), the API-to-database mapping matrix (§33), Drive threat analysis & failure recovery (§34), the formal founder decision register (§35), end-to-end system workflows (§36), detailed phase execution plans (§37), and the QC checklist + final report (§38). Corrects the case-code convention throughout (former `NY-YYYY-NNNNN` → standardized case number `91-SS-D-YYMMDD-CCCC-NAME`).
**Date:** 2026-12-30 (Asia/Calcutta)
**Author role:** Senior Software Architect / Technical Lead / Database Architect / AI Systems Architect / Security Architect / Product Designer
**Controlling inputs:** the Master Architecture Request (2026-12-29) — this document implements it verbatim; prior workspace documents (`NAYA_COMPLETE_ARCHITECTURE_AND_IMPLEMENTATION_PROPOSAL.md` 2026-12-28, `JUNIOR_CITIZEN_FIRST_COMPLETE_IMPLEMENTATION_ARCHITECTURE.md` 2026-12-24, `BUSINESS_PLAN.md`, `README.md`, model audits) used as background and audit material.

**Grounding convention:**
- **[MANDATE]** — fixed by the Master Request; not open for debate.
- **[CONFIRMED]** — established by prior business documents (README / business plan) and treated as settled.
- **[PROPOSED]** — an architectural recommendation in this document, pending owner approval.
- **[OPEN]** — unresolved question needing a decision (collected in §3.3).

**Scope rule:** this is a greenfield blueprint. Every component is classified as **(A) required for initial launch**, **(B) required for later expansion**, **(C) optional improvement**, or **(D) future law-firm infrastructure** (§25.4). Nothing here is assumed already implemented.

---

## Table of Contents

1. [Executive Summary](#1-executive-summary)
2. [Confirmed Business Decisions](#2-confirmed-business-decisions)
3. [Assumptions and Unresolved Questions](#3-assumptions-and-unresolved-questions)
4. [Existing Project Audit](#4-existing-project-audit)
5. [Overall System Architecture](#5-overall-system-architecture)
6. [Technology Stack](#6-technology-stack)
7. [MySQL Database Architecture](#7-mysql-database-architecture)
8. [Complete MySQL Database Schema](#8-complete-mysql-database-schema)
9. [Google Drive Zero-Storage Architecture](#9-google-drive-zero-storage-architecture)
10. [Case Classification](#10-case-classification)
11. [Court Hierarchy](#11-court-hierarchy)
12. [Lawyer Registration](#12-lawyer-registration)
13. [Premium & Recommended Lawyer Engine](#13-premium--recommended-lawyer-engine)
14. [AI Document Processing](#14-ai-document-processing)
15. [Persistent Case Memory](#15-persistent-case-memory)
16. [Citizen Application Modules](#16-citizen-application-modules)
17. [Lawyer Application Modules](#17-lawyer-application-modules)
18. [Admin Application Modules](#18-admin-application-modules)
19. [Frontend Architecture](#19-frontend-architecture)
20. [Backend Architecture](#20-backend-architecture)
21. [API Specifications](#21-api-specifications)
22. [Security and Privacy](#22-security-and-privacy)
23. [Infrastructure and Deployment](#23-infrastructure-and-deployment)
24. [Future Law-Firm Expansion](#24-future-law-firm-expansion)
25. [Repository Structure](#25-repository-structure)
26. [Implementation Roadmap](#26-implementation-roadmap)
27. [Testing Strategy](#27-testing-strategy)
28. [Risks and Mitigation](#28-risks-and-mitigation)
29. [Cost Considerations](#29-cost-considerations)
30. [Final Technical Recommendations](#30-final-technical-recommendations)
31. [Final Architecture Review Findings](#31-final-architecture-review-findings)
32. [Standardized Case Number — Implementation Specification](#32-standardized-case-number--implementation-specification)
33. [API-to-Database Mapping Matrix](#33-api-to-database-mapping-matrix)
34. [Google Drive Threat Analysis & Failure Recovery](#34-google-drive-threat-analysis--failure-recovery)
35. [Founder Decision Register](#35-founder-decision-register)
36. [Complete System Workflows](#36-complete-system-workflows)
37. [Detailed Phase Execution Plans](#37-detailed-phase-execution-plans)
38. [Quality-Control Checklist & Final Report](#38-quality-control-checklist--final-report)

---

## 1. Executive Summary

### 1.1 What this document specifies

A complete, build-from-scratch architecture for the **Nyaya Server / LegalLib** platform: a legal-tech SaaS where individual citizens register, connect their **own Google Drive**, create and classify legal cases, upload case documents into a numbered Drive folder hierarchy, and use **AI to extract facts, build chronologies, generate summaries and case-file reports** — while the platform **never permanently stores original documents** (zero-storage). Citizens can then discover **lawyers** through two distinct sections — **Premium** (paid, verified) and **Recommended** (location-based) — and connect with them. Administrators manage users, lawyers, categories, courts, payments, and the platform itself. The architecture is **tenant-aware by construction** so that a future **law-firm / B2B division** can be added without rebuilding the citizen product.

### 1.2 The six load-bearing decisions

| # | Decision | One-line rationale |
|---|----------|--------------------|
| D-1 | **Modular monolith** (Python 3.12 + FastAPI), not microservices | One team, one deployable, one schema; module boundaries in code, not in network hops. Microservices are unjustified at launch scale. |
| D-2 | **MySQL 8.4 (InnoDB)** as the single primary database; **Redis 7** for sessions, cache, rate-limiting, and the job queue | [MANDATE] MySQL. All state lives in one transactional store; Redis holds only ephemeral/derivable state. No TiDB, no MongoDB. |
| D-3 | **Client-owned Google Drive, zero-storage** | Originals stay in the client's Drive. MySQL stores Drive file/folder **IDs**, metadata, extracted text and AI outputs. Temporary processing data is TTL-burned. This is the platform's defining constraint and its strongest privacy story. |
| D-4 | **React (TypeScript, Vite) SPA** for citizen + lawyer portals; separate **React admin app** | [MANDATE] React. One shared component library; admin gets its own bundle/threat model. |
| D-5 | **Provider-agnostic AI orchestration layer** (task catalog, structured outputs, citation gate, confidence scoring) over any model endpoint (existing licensed endpoint, commercial API, or later self-hosted) | The AI vendor is a swappable dependency, never an architectural commitment. Hallucination control is enforced at the orchestration layer, not hoped for from the model. |
| D-6 | **Tenant-aware schema from day one** (`segment`, `owner_*` keys, storage/model-provider abstractions) | The future law-firm division plugs in as a new segment with its own storage adapter, AI config, and permission model — no citizen-app rewrite. |

### 1.3 What the platform does (product surface)

- **Citizen:** register → accept versioned terms (mandatory, audited) → connect Google Drive (app-scoped OAuth) → create a case (division + category + court) → documents auto-organized into a numbered Drive folder tree → AI extracts, classifies, summarizes, builds the fact/timeline skeleton → persistent case memory across conversations → case-file report → find a lawyer (Premium / Recommended sections) → connect → pay (report tiers; senior review) → notifications.
- **Lawyer:** register → profile + qualifications + practice areas + multiple office locations → bar-council verification → optional **Premium** registration (payment-verified, subscription-validity-linked) → receive client enquiries → manage visibility.
- **Admin:** user/lawyer management, verification queue, category & court & gazetteer administration, premium subscription & payment management, recommendation oversight, reports/analytics, complaints/support, audit logs, platform settings.

### 1.4 What this document deliberately does NOT do

- No application code, no migrations executed, no service started/stopped/restarted, no model touched, no infrastructure changed, no commits pushed.
- No assumption that any prior design document's stack survives unchanged: where the Master Request overrides prior documents (PostgreSQL → **MySQL**, Next.js → **React**, partner-referral model → **Premium/Recommended lawyer directory**), this document follows the Master Request and flags the delta in §3.
- No promise that AI output is legal advice. Every AI artifact carries disclaimers, source citations, confidence scores, and lawyer-review checkpoints (§14.9, §22.9).

### 1.5 Reading guide

- Implementers: start with §5 (architecture), §8 (schema), §25 (repo layout), §26 (roadmap).
- Reviewers: §3 (assumptions/open questions) and §30 (recommendations + approval gates).
- Product owners: §2 (confirmed decisions), §10–§13 (classification, courts, lawyers), §29 (costs).

---

## 2. Confirmed Business Decisions

Decisions treated as settled inputs (from the Master Request and prior business documents). These constrain the architecture; they are not re-litigated here.

### 2.1 From the Master Request (2026-12-29) — [MANDATE]

| ID | Decision |
|----|----------|
| M-1 | Primary database is **MySQL** (InnoDB). **TiDB and MongoDB are excluded.** |
| M-2 | **Redis** is used for caching, sessions, and temporary coordination. |
| M-3 | Frontend is **React**. |
| M-4 | **Client-owned Google Drive** is the document store. The application maintains **no permanent internal document repository**. |
| M-5 | **GitHub** is the source-control system; CI/CD flows developer → GitHub → tests → build → deploy. |
| M-6 | The project is **greenfield**: design everything from scratch; no existing application to preserve. |
| M-7 | Citizens are the initial customer segment; **law-firm/B2B expansion is a later, architecturally separated** division. |
| M-8 | Two lawyer categories: **Premium** (paid registration fee, verified, payment-linked) and **Recommended** (non-premium, location-based). Two distinct UI sections; paid placement visibly labeled. |
| M-9 | Case divisions: **Civil** and **Criminal**; initial subcategories **Family, Labour, Consumer**; classification is **database-driven and admin-configurable** (no code changes to add categories). |
| M-10 | Court levels: **Magistrate, Sessions, High Court, Supreme Court**; bench types (**Single, Division, Larger**) modeled **separately** from court level; Sessions + Magistrate = subordinate judiciary. |
| M-11 | AI processing must not establish a permanent document repository; temporary processing data must be discarded; AI output is **not** verified legal advice; disclaimers + lawyer-review checkpoints are mandatory. |
| M-12 | Persistent case memory must reconstruct context across conversations **without reprocessing all original documents**. |
| M-13 | Users must accept **mandatory Terms & Conditions** before upload/processing: consent checkbox, terms version, acceptance timestamp, user ID, consent purpose, withdrawal process, audit record. |
| M-14 | Three environments (dev / staging / prod); the team's "nightly production→development backup" idea must be evaluated — **real production personal data must not be copied into development without anonymization or an approved secure process**. |
| M-15 | Deliverable: one Markdown architecture document; **no implementation until owner approval**. |

### 2.2 From prior business documents — [CONFIRMED]

| ID | Decision | Source |
|----|----------|--------|
| B-1 | Brand: parent **NYAYALIB** (India) + **LEGALLIB** (France) + product **junior**; domains `nyayalib.com/.in/.ai`, `legaljunior.com` available; `legallib.com/.fr` parked. | README v2.1 |
| B-2 | Markets: **Chennai (India) + France from day one** (second market, not Y3). | README v2 |
| B-3 | Storage model: **Google Drive-first**; documents stay in the client's own Drive; platform stores references + metadata + AI outputs. | README v2 |
| B-4 | Citizen pricing (India): free ≤200 KB; report tiers **₹999 / ₹1,999 / ₹2,999 / ₹3,999** by document volume; **₹499 senior review**; storage revenue concept ₹9/100 MB/month (future). | BUSINESS_PLAN §3.6 |
| B-5 | Lawyer-side economics (prior model): partner tiers copper ₹2,000 / silver ₹5,000 / gold ₹9,000 referral budgets, CPC ₹199–399 per contact exchange, ₹1,000/month partner fee. **Note:** the Master Request reframes this as **Premium registration + location-based Recommended directory** — the architecture in §12–§13 implements the new model; the old CPC/referral-budget mechanics are carried as a possible later monetization variant, not the default. | BUSINESS_PLAN §3.7 |
| B-6 | Two-segment rule: citizen segment served by the licensed/shared platform; firm segment by isolated self-hosted infrastructure. Drives §24. | README v2 |
| B-7 | AI capacity context: a live licensed model endpoint exists in the environment (recorded 2026-12-23/24: `agentia-max:45674`, Qwen3.8-27B-NVFP4, OpenAI-compatible). The architecture treats the model endpoint as a **configurable dependency** (see §6.4, §14.1) and does not couple to any specific endpoint. | SERVER_MODEL_AUDIT, NAYA proposal |
| B-8 | Trust core: **fact traceability** — every AI-stated fact must trace to a source document/page; this is the product's differentiator and a hard architectural requirement. | JUNIOR citizen-first doc |
| B-9 | No fine-tuning on client data; persistent memory is a data-design problem, not a model-memory problem. | Prior architecture docs |

### 2.3 Non-negotiable product constraints (carried forward)

1. **Zero permanent document storage** — originals only in the client's Drive (§9).
2. **Fact traceability** — citations with page references on every AI claim (§14.9).
3. **AI ≠ legal advice** — disclaimers everywhere AI output is shown (§22.9).
4. **Consent before processing** — versioned, timestamped, withdrawable, audited (§22.6).
5. **Payment ≠ expertise** — Premium placement is labeled sponsorship, never a quality endorsement (§13.5).
6. **Indian judicial accuracy** — court model must not flatten the real hierarchy (§11).
7. **Firm expansion without citizen rewrite** — tenant-aware schema + adapters (§24).

---

## 3. Assumptions and Unresolved Questions

### 3.1 Assumptions (stated, to be confirmed)

| # | Assumption | Basis / risk if wrong |
|---|------------|----------------------|
| A-1 | **MySQL 8.4 LTS** is the target version (InnoDB, `utf8mb4`, native JSON, SPATIAL indexes, FULLTEXT). Any 8.x LTS works; the schema avoids 8.4-only features. | Low risk; managed-DB equivalents (RDS/Aurora/Cloud SQL) all ship 8.x. |
| A-2 | **Python 3.12 + FastAPI** is the recommended backend (§6.3). The Master Request leaves the backend language open; Python is chosen for the document/AI processing ecosystem and team continuity. | Medium risk if the team prefers TypeScript end-to-end — §6.3 gives the full trade-off. |
| A-3 | **React SPA (Vite)** satisfies the "React" mandate; Next.js (also React) is an acceptable alternative if SSR/SEO becomes important for public landing pages. §19 recommends SPA + a thin static marketing site. | Low risk. |
| A-4 | The **existing licensed model endpoint** (B-7) is available for citizen AI at launch, **or** a commercial LLM API is procured. The architecture is agnostic; cost model differs (§29). | Medium — capacity/latency is the top operational risk (§28 R-1). |
| A-5 | **Razorpay** is the payment gateway (UPI-first, India; international cards for France via the same gateway or Stripe later). | Low risk; gateway is behind a PaymentProvider interface. |
| A-6 | Launch geography for lawyer discovery is **Tamil Nadu first** (Chennai, Madurai, Coimbatore, Ariyalur, Perambalur examples), with the gazetteer schema supporting all of India from day one. | Low risk. |
| A-7 | **Tamil + English** are the launch languages for OCR/extraction and UI; Hindi and French follow. | Medium — Tamil OCR quality is a measured risk (§28 R-4). |
| A-8 | The platform is a **data fiduciary** under India's DPDP Act, 2023 for citizen data; Google is a separate processor for Drive-hosted originals. Compliance design in §22. | High if mis-scoped — see O-6. |
| A-9 | One **logical case** maps to one Drive case folder; a user may have many cases; a document belongs to exactly one case (or to profile/evidence areas outside cases). | Low risk. |
| A-10 | Lawyer accounts are **users with the `lawyer` role** (one identity, role-gated portals), not a separate user base. | Low risk; keeps auth/session/audit unified. |
| A-11 | The admin application is operated by a small internal team; admin actions are fully audited and privileged (MFA required). | Low risk. |
| A-12 | Environments: dev (local Docker), staging (small VPS, synthetic data), prod (VPS or managed cloud, real data). The model endpoint is **not** part of the app's deployable set. | Low risk. |
| A-13 | Time zone convention: all timestamps stored **UTC**; UI renders Asia/Calcutta (and Europe/Paris for FR). | None. |
| A-14 | Money is always `DECIMAL(10,2)` (or `(12,2)` for aggregates) in INR/EUR; currency stored explicitly; **no floats**. | None. |
| A-15 | "Zero storage" permits **transient** processing of document content in worker memory/tmpfs and **persistent** storage of *derived* data (extracted text, facts, summaries) in MySQL, subject to retention and deletion policies (§9.7, §22.7). The Master Request explicitly anticipates this ("Do not assume that Google Drive access means the application never temporarily processes document content"). | Medium — retention of extracted text is a DPDP-sensitive choice; flagged O-4. |

### 3.2 Deltas from prior documents (explicit reconciliation)

| # | Prior position | Master Request position | Resolution in this document |
|---|----------------|-------------------------|------------------------------|
| Δ-1 | PostgreSQL 16 + pgvector (hybrid semantic+keyword RAG) | **MySQL** primary; no TiDB/MongoDB | MySQL 8.4 single store. Keyword leg via **MySQL FULLTEXT**; vector leg **deferred** behind a `RetrievalStore` interface, optionally served by **Redis Stack (RediSearch)** — Redis is already mandated, so no new database is introduced (§7.6, §14.7). |
| Δ-2 | Next.js frontend | **React** | React SPA (Vite) + React admin app; Next.js noted as acceptable alternative (§19). |
| Δ-3 | "Partner lawyer recommendation + secure case transfer to firm" (CTP-v1) | **Premium (paid) + Recommended (location-based) lawyer directory** with a ranking engine | §12–§13 implement the directory model in full. The secure-transfer protocol is **not** part of launch; it is preserved as a future law-firm feature (§24.6) because the firm division will need case hand-off. |
| Δ-4 | Firm stage = separate per-firm box + separate DB (two-zone model) | Firm expansion must not break the citizen app; shared vs separate modules to be proposed | §24 proposes **shared core + tenant boundary**: same codebase, tenant-scoped data, pluggable storage/AI adapters; per-firm isolated deployments remain the option for the private-AI segment (B-6). |
| Δ-5 | Citizen segment "runs without a server" on the licensed platform (business model) | Full server architecture for citizens | The **server** (this document) is the platform of record for identity, cases, Drive refs, payments, lawyers, admin. The **AI compute** may still be the shared licensed endpoint or a commercial API — that is a capacity/cost decision, not an architecture change (§6.4). Flagged O-2. |
| Δ-6 | Job tables in Postgres for background work | Redis mandated for temporary coordination | **Celery + Redis** (broker + results); durable job state mirrored in MySQL `ai_jobs`/`processing_history` for audit and recovery (§20.5). |

### 3.3 Open questions (need owner decision before or during Phase 1)

| ID | Question | Options | Default if unanswered | Blocking? |
|----|----------|---------|----------------------|-----------|
| O-1 | Which model endpoint serves citizen AI at launch? | (a) existing licensed endpoint `agentia-max:45674`; (b) commercial API (per-token); (c) self-hosted on a new box | (a) if capacity holds, else (b) | Phase 4 start |
| O-2 | Is the "citizen without a server" business-model line still in force, or does the full server (this document) replace it? | Clarify commercial framing | Architecture proceeds with full server; AI compute stays swappable | No (commercial, not technical) |
| O-3 | Premium lawyer pricing: one-time registration fee, monthly, or annual subscription? Amounts? | e.g., ₹4,999/yr or ₹499/mo (illustrative) | Annual subscription, amount TBD | Phase 5 (payments) |
| O-4 | Retention of **extracted text** (derived data): keep indefinitely with the case, or purge after report generation? | Keep (needed for case memory) vs purge (minimization) | Keep with case; purge on case deletion/account deletion | No, but affects DPDP posture |
| O-5 | Do lawyers get **case access** (view client case file) after a connection, or only contact exchange? | Contact-only vs shared-case-view | Contact-only at launch; shared view is a later feature | Phase 5 |
| O-6 | DPDP: is the company a "significant data fiduciary"? Who is the data principal consent interface owner? French RGPD scope for FR market? | Legal review | Proceed with conservative fiduciary design (§22) | No, but legal sign-off needed pre-launch |
| O-7 | Bar-council verification: manual admin review of uploaded certificates, or automated (bar council digitized-roll lookup)? | Manual first; automation later | Manual admin review | Phase 5 |
| O-8 | France market parity at launch: full feature parity or reduced (language, courts, pricing only)? | Full parity vs India-only launch + FR later | India-only launch; FR schema-ready (currency, locale, court model extensible) | Phase 7 |
| O-9 | Should the platform offer **direct in-app document upload** (bypassing Drive) as a convenience for small files? | Drive-only (purest zero-storage) vs hybrid | Drive-only for originals; small files (<200 KB free tier) may be Drive-uploaded by the app on the user's behalf (still lands in the user's Drive) | Phase 2 |
| O-10 | Notification channels at launch: in-app + email only, or also SMS/WhatsApp? | In-app + email; SMS later | In-app + email | Phase 6 |
| O-11 | Read-replica threshold: when to add a MySQL read replica? | At sustained >60% CPU on primary or p95 query degradation | Vertical scale first; replica is Phase 7+ | No |
| O-12 | Admin MFA: TOTP only, or hardware keys? | TOTP | TOTP | Phase 6 |

---

## 4. Existing Project Audit

Per the Master Request this is a **greenfield** project (§19): no existing application, repository, backend, frontend, or database is preserved. The audit below therefore covers (a) what physically exists in the workspace, (b) what prior design documents contribute, and (c) what is verified vs planned.

### 4.1 Physical state of the workspace (inspected 2026-12-29, read-only)

- **No application code exists.** The workspace `/home/realmont/workspace/L01-My junior/` is **not a git repository** and contains **no source tree, no package manifests, no Dockerfiles, no CI configuration, no database files**.
- It contains **planning documents** (Markdown), **research notes**, **pitch decks** (PPTX + generator scripts), and a `NAYA_DELIVERABLES/` diagram set (draw.io + PNG).
- A `.pdf-tmp/` scratch directory holds one test PDF/text pair (tooling residue, not product data).

**Conclusion:** there is nothing to migrate, preserve, or audit at the code level. The "existing project" is a body of **design documents and a business plan**, plus one **live AI model endpoint** in the broader environment (below).

### 4.2 Inventory of prior design documents (inputs to this blueprint)

| Document | Date | Role in this blueprint |
|----------|------|------------------------|
| `README.md` (v2.1) | 2026-12-13/28 | Brand, markets, Drive-first storage, two-segment rule, open-items list. Source of B-1…B-3, B-6. |
| `BUSINESS_PLAN.md` | 2026-12-13 | Pricing tiers, partner-referral economics, market sizing, financial model. Source of B-4, B-5. |
| `JUNIOR_CITIZEN_FIRST_COMPLETE_IMPLEMENTATION_ARCHITECTURE.md` | 2026-12-24 | Prior "controlling" architecture: 12 architecture decisions, 15-step citizen workflow, ~37-table schema (Postgres), 5-plane case memory, fact-traceability design. **Adapted** to MySQL here; its workflow/memory designs are reused (§15). |
| `NAYA_COMPLETE_ARCHITECTURE_AND_IMPLEMENTATION_PROPOSAL.md` | 2026-12-28 | Latest proposal: two-zone model, CTP-v1 secure transfer, decision register, scaling axes. **Partially superseded** by the Master Request (Δ-1…Δ-6); its RAG/memory/scaling analyses are reused. |
| `JUNIOR_COMPLETE_PROJECT_ARCHITECTURE.md`, `JUNIOR_TECHNICAL_PROPOSAL.md`, `JUNIOR_MODULES_AND_DEVELOPMENT_ROADMAP.md`, `JUNIOR_CUSTOMER_WORKFLOW_AND_CASE_MEMORY.md`, `JUNIOR_AI_MODEL_SELECTION.md`, `MODEL_SELECTION_RECOMMENDATION.md`, `SERVER_MODEL_AUDIT.md`, `OPEN_QUESTIONS_AND_RISKS.md`, `JUNIOR_TECHNICAL_RISKS_AND_OPEN_QUESTIONS.md`, `AGENTIA_LEGAL_DUAL_INSTANCE_ASSESSMENT.md` | 2026-12-22…23 | Supporting analyses: model selection, server capacity, dual-instance assessment, risk registers. Used for §28 risk grounding and §29 costs. |
| `legal-sources-toa-report.md`, `legal-websites-accessibility-report.md` | 2026-12-29 | Legal-source accessibility (Kanoon et al.) — informs the `legal_refs` design (§8.4) and post-MVP legal-content ingestion. |
| `research/` (12 files) | various | Market research (India, France, domains, branding, government, competitors, verifications, trademark). |
| `NAYA_DELIVERABLES/` | 2026-12-25 | Diagram sources (draw.io) for the prior proposal. |

**Reusable assets (design-level, not code):** the 15-step citizen workflow; the 5-plane persistent case memory model; the fact/fact_source/conflict/correction traceability schema; the CTP-v1 transfer protocol spec (reserved for §24.6); the model-selection benchmark methodology; the risk register.

### 4.3 Verified infrastructure context (from prior audits, recorded in workspace docs)

| Fact | Status | Relevance |
|------|--------|-----------|
| A machine `gx10-01` hosts a **live** OpenAI-compatible model endpoint (`agentia-max:45674`), Qwen3.8-27B-NVFP4, ~21.4 GB weights, verified live 2026-12-23/24. | [VERIFIED in docs] | Candidate citizen AI endpoint (O-1). The app must treat it as an external dependency with a registered key; it is **not** restarted or reconfigured by the platform. |
| Endpoint was observed internet-reachable with keyless fail-open at audit time. | [VERIFIED in docs] | Security decision: the platform uses a **dedicated registered key** and never relies on keyless access; endpoint hardening is a separate ops task outside this blueprint's scope. |
| No embedding model currently deployed; no vector store. | [VERIFIED in docs] | Confirms the Δ-1 path: keyword-first retrieval; vector leg deferred (§7.6). |
| Planned (not built): per-firm GB10-class box with `agentia-legal:45675`. | [PLANNED] | Belongs to §24 (firm stage), not launch. |

### 4.4 Gaps this blueprint closes

1. **No MySQL schema existed** — §7–§8 provide the complete InnoDB schema (≈55 tables) with types, keys, indexes, examples.
2. **No lawyer directory design existed** (prior docs only had partner-referral + a `lawyer_recommendations` stub) — §12–§13 provide registration, verification, premium lifecycle, gazetteer, geo-search, and the two-section ranking engine.
3. **No court model existed** — §11 provides the level/bench separation, Indian jurisdiction mapping, and case↔court assignment.
4. **No DB-driven category system existed** — §10 provides the division/category/subcategory model with multi-division assignment and admin CRUD.
5. **No Drive zero-storage operational spec existed** (prior docs assumed Drive storage but did not specify OAuth scoping, token encryption, quotas, multi-account, disconnection/recovery) — §9 provides it in full.
6. **No CI/CD, environments, or backup policy existed** — §23 provides it, including the safe treatment of the "nightly prod→dev backup" idea (M-14).
7. **No consent/DPDP design existed** — §22 provides versioned consent, withdrawal, audit, and the disclaimer-limitation analysis (M-13).

### 4.5 Audit conclusion

The greenfield premise holds: **nothing to preserve technically; much to reuse intellectually.** The prior documents' strongest designs (case memory, fact traceability, workflow, risk analysis) are carried into this blueprint; their stack choices (Postgres/pgvector/Next.js) are replaced per the Master Request with explicit deltas (Δ-1…Δ-6). The single external dependency worth preserving is the live model endpoint (B-7), and it is preserved as a **configurable** dependency, not a hard coupling.

---

## 5. Overall System Architecture

### 5.1 Architecture style: modular monolith [PROPOSED — decision D-1]

**Proposed solution.** One deployable backend service (FastAPI) organized into **modules** (auth, users, cases, categories, courts, drive, documents, ai, conversations, lawyers, recommendations, payments, subscriptions, notifications, admin) with strict internal boundaries: each module owns its tables, its services, and its API routers; cross-module calls go through typed service interfaces, never raw table access. One React web app (citizen + lawyer portals), one separate React admin app, one MySQL instance, one Redis instance, one Celery worker fleet.

**Why needed.** Launch scale is a single small team and modest traffic. A monolith gives: one transaction boundary across payments/subscriptions (M-14-grade consistency), one migration chain, one deploy/rollback unit, trivial local development, and no premature network-partitioning problems. Module boundaries in code keep the future firm division (§24) achievable without a rewrite.

**Alternatives considered.**
- *Microservices (per-domain services):* rejected — 10+ services, 10+ deploys, distributed transactions for payment+subscription, ops burden far beyond launch scale; the Master Request explicitly warns against unnecessary complexity (§19.1).
- *Monolith + separate AI service:* partially adopted — AI *orchestration* is a module, but the heavy document-processing *workers* run as separate **processes** (Celery workers) sharing the same codebase and database. Process separation where CPU/IO intensity demands it; service separation nowhere.
- *Serverless (Lambda-style):* rejected — long-running document processing (minutes) fits poorly; cold starts hurt the citizen experience; VPS + containers are simpler and cheaper at this scale.

**Advantages:** single deployable; ACID across all business state; simple secrets/env; easy to test end-to-end; scales vertically first (cheap).
**Disadvantages:** one codebase to grow; a bug in any module can affect all; horizontal scaling is per-process, not per-service.
**Dependencies:** none (foundational decision).
**Risks:** codebase sprawl → mitigated by module lint rules (import boundaries) and per-module test suites (§27).
**Implementation complexity:** low at launch; the discipline cost is continuous.

### 5.2 Component map (launch)

```mermaid
flowchart TB
    subgraph CLIENTS["CLIENTS"]
        C1["Citizen browser<br/>(React SPA)"]
        C2["Lawyer browser<br/>(React SPA, /lawyer)"]
        C3["Admin browser<br/>(React admin app)"]
    end

    subgraph EDGE["EDGE"]
        CF["Cloudflare / DNS + WAF + TLS"]
    end

    subgraph APP["APPLICATION (Docker Compose, per environment)"]
        WEB["Static hosting<br/>React bundles (nginx)"]
        API["API service<br/>FastAPI (stateless, x1..n)"]
        WK["Worker fleet<br/>Celery (extract / ocr / ai / sync)"]
        BEAT["Scheduler<br/>Celery beat (sync, expiry, backups)"]
    end

    subgraph DATA["DATA PLANE"]
        MY[( "MySQL 8.4<br/>InnoDB — single source of truth")]
        RD[( "Redis 7<br/>sessions · cache · rate-limit ·<br/>Celery broker/results · locks")]
    end

    subgraph EXT["EXTERNAL DEPENDENCIES"]
        GDR["Google Drive API<br/>(client-owned originals)"]
        GOAUTH["Google OAuth 2.0"]
        LLM["Model endpoint(s)<br/>licensed / commercial API<br/>(chat + structured output)"]
        OCR["OCR / STT providers<br/>(PaddleOCR local, STT API)"]
        PAY["Razorpay<br/>(orders, webhooks)"]
        MAIL["Email / SMS provider"]
        GH["GitHub<br/>(source + CI/CD)"]
    end

    C1 --> CF
    C2 --> CF
    C3 --> CF
    CF --> WEB
    CF --> API
    WEB -. "static assets" .-> CF
    API --> MY
    API --> RD
    WK --> MY
    WK --> RD
    WK --> GDR
    WK --> LLM
    WK --> OCR
    BEAT --> RD
    API --> PAY
    API --> MAIL
    PAY -- "webhooks" --> API
    API -- "OAuth redirect" --> GOAUTH
    API -- "token exchange" --> GOAUTH
    GH -- "CI/CD" --> APP
```

**Reading the diagram:**
- **Stateless API** behind the edge: any replica can serve any request; sessions live in Redis, not in-process. This is what makes horizontal scaling and rolling deploys trivial.
- **Workers are the only component that touches document bytes.** The API never downloads originals; it enqueues jobs. Workers download to tmpfs, process, persist *derivatives*, and burn the temp data (§9.7).
- **MySQL is the single source of truth** for everything durable. Redis holds only what is cheaply rebuildable (sessions, caches, queue state, counters). Losing Redis must never lose business state.
- **External dependencies are all behind interfaces** (DriveClient, ModelProvider, OcrProvider, PaymentProvider, NotifyProvider) so each can be swapped or mocked in tests.

### 5.3 Runtime topology per environment

| Component | Dev | Staging | Prod |
|-----------|-----|---------|------|
| React web bundle | `vite dev` (HMR) or nginx | nginx container | nginx container (CDN-cached) |
| React admin bundle | same, separate port | separate nginx | separate nginx (IP-restricted route) |
| API | 1 container | 1 container | 1–2 containers (behind LB) |
| Celery workers | 1 (all queues) | 1–2 | 2–4 (split queues: `extract`, `ai`, `sync`, `default`) |
| Celery beat | 1 | 1 | 1 (singleton lock in Redis) |
| MySQL | container, volume | container, volume | container, volume, nightly backup job |
| Redis | container | container | container, AOF `everysec` |
| Model endpoint | mock (test double) or licensed | licensed/commercial | licensed/commercial (O-1) |
| Data | synthetic seed only | synthetic + anonymized fixtures | real |

### 5.4 Communication patterns

| Pattern | Where | Notes |
|---------|-------|-------|
| REST/JSON over HTTPS | All browser ↔ API | Versioned `/api/v1`; OpenAPI-generated TS client. |
| SSE (Server-Sent Events) | Chat streaming, job progress | Lightweight; Redis pub/sub fans out worker progress to the right session. |
| Async jobs (Celery) | Document processing, AI runs, Drive sync, report rendering | Durable state mirrored in MySQL (`ai_jobs`, `processing_history`) so a crashed worker is recoverable and auditable. |
| Webhooks (inbound) | Razorpay payment events | Signature-verified, idempotent handlers (§21.12). |
| Scheduled (beat) | Drive re-authorization checks, subscription expiry sweeps, backup triggers, stale-job reaper | Idempotent, locked via Redis. |
| Direct (no queue) | Reads, writes, auth, search | Synchronous; sub-second targets. |

### 5.5 Failure-domain summary

| Failure | Blast radius | Recovery |
|---------|--------------|----------|
| API container down | Requests fail; no data loss | Container restart / second replica |
| Worker down mid-job | One document stuck in `processing` | Reaper marks `failed`; user retries; idempotent re-run (§20.5) |
| Redis down | Sessions lost (re-login), queue backlog buffered on disk by Celery (broker persistence) | Restart; AOF replay; no business data loss |
| MySQL down | Full outage | Failover to replica (Phase 7+) or restore from backup (RTO target §23.8) |
| Google API degraded | Uploads/syncs delayed; reads of cached metadata work | Backoff + retry; jobs park in queue; user sees "sync pending" |
| Model endpoint down | AI features degraded; case management unaffected | Provider fallback (if configured); queue absorbs burst |
| Payment gateway down | New payments fail; existing subscriptions unaffected | Retry UX; webhook catch-up on recovery |

---

## 6. Technology Stack

### 6.1 Stack summary

| Layer | Choice | Mandate? | Alternatives considered |
|-------|--------|----------|--------------------------|
| Frontend (citizen+lawyer) | **React 19 + TypeScript + Vite** | React [MANDATE] | Next.js (acceptable; SPA chosen for simplicity, §19) |
| Frontend (admin) | **React 19 + TypeScript + Vite** (separate app) | — | Reuse of web app with route guards (rejected: different threat model) |
| UI kit / styling | Tailwind CSS + shadcn/ui; i18next (ta/en/hi/fr) | — | MUI, Ant Design |
| State/data | TanStack Query (server state), Zustand (client state) | — | Redux Toolkit, RTK Query |
| Routing | react-router v7 | — | TanStack Router |
| Backend language | **Python 3.12** | — | Node/TypeScript, Go, Java (§6.3) |
| Web framework | **FastAPI** (async, OpenAPI-native) | — | Django, Litestar, Flask |
| ORM / migrations | **SQLAlchemy 2.0 + Alembic** | — | Django ORM, Tortoise, raw SQL |
| Validation | Pydantic v2 | — | — |
| Primary DB | **MySQL 8.4 LTS (InnoDB)** | [MANDATE] | MariaDB (compatible alt), managed RDS/Aurora/Cloud SQL |
| Cache / sessions / queue | **Redis 7** | [MANDATE] | Memcached (no data structures), Postgres-only (excluded) |
| Job queue | **Celery 5** (Redis broker) | — | arq, RQ, Dramatiq (§6.5) |
| Auth | Session cookies (Argon2id passwords) + Redis session store; optional TOTP MFA for admins | — | JWT-only (rejected for cookie UX + revocation), OAuth social login (later) |
| Drive integration | `google-api-python-client` (Drive v3) + OAuth2 via `authlib` | — | REST direct (rejected: token handling, batching) |
| PDF extraction | PyMuPDF (fitz) | — | pdfplumber, pypdf |
| OCR | **PaddleOCR** (Tamil+English) local in worker; Tesseract fallback | — | Commercial OCR APIs (fallback path) |
| Word/Office | python-docx, python-pptx | — | — |
| Audio/video | ffmpeg (decode) + STT provider (O-10/O-1 class decision) | — | whisper.cpp local (optional) |
| AI orchestration | In-house task-catalog layer over OpenAI-compatible chat API (structured outputs, retries, citation gate) | — | LangChain/LlamaIndex (rejected: abstraction tax; §14.3) |
| Payments | **Razorpay** (orders + webhooks) | — | Stripe (FR later), Cashfree |
| Email | Transactional provider (SES/Resend class) + SMTP fallback | — | — |
| Containerization | Docker + Docker Compose | — | Kubernetes (rejected at launch scale) |
| CI/CD | **GitHub Actions** | GitHub [MANDATE] | GitLab CI, CircleCI |
| Monitoring | Prometheus + Grafana + structured JSON logs (Loki optional); Sentry for errors; Uptime Kuma for liveness | — | Datadog/New Relic (cost) |
| Testing | pytest, pytest-asyncio, Testcontainers (MySQL/Redis), Playwright (E2E), k6 (load), httpx (API) | — | — |
| Secrets | GitHub Actions secrets → env at deploy; `.env` per environment (git-ignored); no secrets in images | — | Vault (overkill at launch), SOPS (acceptable) |

### 6.2 Responsibility of each component (what each one is *for*)

| Component | Sole responsibility | Explicitly NOT responsible for |
|-----------|--------------------|-------------------------------|
| React web app | Rendering, navigation, form UX, calling the API, streaming display | Business logic, auth decisions, any document handling |
| React admin app | Admin surfaces only; MFA-gated | Citizen/lawyer features |
| API service | Identity, authorization, validation, orchestration of synchronous operations, API contracts | Long-running work, document byte handling, model calls (except tiny synchronous ones, e.g., name classification — and even those are queued by default) |
| Celery workers | Everything that takes >2 s or touches bytes: extraction, OCR, AI runs, Drive sync, report PDF rendering, backup triggers | User-facing latency (they report progress via Redis) |
| MySQL | All durable state: identity, cases, Drive refs, metadata, AI outputs, payments, audit | Anything ephemeral (sessions, counters, queue state) |
| Redis | Sessions, caches, rate-limit windows, Celery broker/results, distributed locks, SSE fan-out | Durable business state (anything in Redis must be rebuildable from MySQL) |
| Google Drive | Original document custody (client-owned) | Metadata authority (MySQL is authoritative for what the platform knows) |
| Model endpoint | Text generation / structured extraction | Truth (outputs pass the citation gate before persistence) |
| Razorpay | Card/UPI capture, refunds, settlement | Order state authority (MySQL `payments` is authoritative; webhooks reconcile) |

### 6.3 Backend language decision [PROPOSED]

**Proposed:** Python 3.12 + FastAPI.

**Why needed.** (1) The document-processing stack is Python-native (PyMuPDF, PaddleOCR, python-docx, ffmpeg bindings) — choosing another language means shelling out to Python sidecars anyway, splitting the codebase. (2) FastAPI gives async I/O (important for many concurrent Drive API calls and model streaming), native OpenAPI (the API spec in §21 is generated, not hand-written), and Pydantic validation shared with the worker code. (3) Team continuity: all prior tooling in this project (model audits, deck generators, diagram scripts) is Python. (4) Celery/RQ/arq ecosystems are deepest in Python.

**Alternatives considered.**
- **Node.js/TypeScript (NestJS):** one language end-to-end with the React apps; excellent DX; but the document/OCR/AI ecosystem is weaker (pdfjs, tesseract.js are workable but less capable for scanned-Tamil OCR; no PaddleOCR without a Python bridge). Would force a Python sidecar for the heaviest jobs → two stacks, one benefit.
- **Go (Gin/Echo):** superb concurrency and single-binary deploys; weak document-processing ecosystem (gofitz exists, OCR via cgo); slower to build the AI-orchestration layer; team ramp-up cost.
- **Java (Spring Boot):** enterprise-grade, strong typing; heaviest stack; smallest fit for an AI/document product; overkill.
- **Django (Python):** batteries included (admin, ORM, auth) — attractive, but its sync-default request cycle and admin panel (which we'd replace with the custom React admin) make FastAPI the better fit for an API-first, async-heavy service.

**Advantages:** single language across API + workers + scripts; best-in-class document/AI tooling; fast iteration; OpenAPI-first.
**Disadvantages:** GIL (irrelevant — we scale by processes/containers, and heavy work is in native libs that release the GIL); Python packaging churn (mitigated by lockfiles + pinned images); raw CPU throughput vs Go (not a bottleneck here).
**Dependencies:** none (foundational).
**Risks:** team Python skill (assumed present from prior tooling); mitigated by strict typing (`mypy --strict` on core modules) and lint gates.
**Implementation complexity:** low.

### 6.4 AI orchestration decision [PROPOSED]

**Proposed:** an in-house **task-catalog orchestration layer** (module `ai`) that talks to any **OpenAI-compatible** `/chat/completions` endpoint. Each AI capability is a *task* with: a versioned prompt template, a structured-output schema (JSON), a max-token budget, a retry policy, a temperature/presence setting, and a **post-validation gate** (citation integrity, schema conformance, confidence floor). The provider is a configuration object (`base_url`, `api_key_ref`, `model`, `capabilities`), so switching licensed endpoint ↔ commercial API ↔ self-hosted box is a config change, not a code change.

**Why needed.** The Master Request forbids assuming AI output is verified (§M-11) and the trust core (B-8) demands fact traceability. Both are enforced *around* the model, not by it. A task catalog also makes cost accounting (per-task token ledgers → `ai_calls`) and benchmarking (golden sets, §27.5) mechanical.

**Alternatives considered.** LangChain / LlamaIndex (rejected: indirection, version churn, hard to audit prompt→output lineage for a compliance-sensitive product); raw SDK calls scattered per feature (rejected: no central gate, no cost ledger, no versioning).

**Advantages:** auditable (every call logged with task id, prompt version, model, tokens, cost); swappable providers; enforceable quality gates; deterministic replay for debugging.
**Disadvantages:** we build and maintain the layer (~1–2 kLOC); no community retrieval abstractions (we don't need them — retrieval is our own §14.7).
**Dependencies:** O-1 (endpoint choice) affects config only, not code.
**Risks:** provider API drift (mitigated: capability negotiation + contract tests in CI against the mock provider).
**Implementation complexity:** medium.

### 6.5 Background job decision [PROPOSED]

**Proposed:** **Celery 5** with Redis as broker and result backend; four named queues (`extract`, `ai`, `sync`, `default`); results mirrored to MySQL (`ai_jobs.status`, `processing_history`) for durability and audit; **idempotency keys** on every job (document id + attempt) so redelivery is safe; exponential backoff with jitter; dead-letter handling via a `failed` state + admin requeue.

**Why needed.** Document processing is the long pole (seconds to minutes); it must not hold API connections; it must survive worker crashes; it must be observable and retryable.

**Alternatives considered.** arq (asyncio-native, lighter — viable, but smaller ecosystem for priorities/routing and less battle-tested at scale); RQ (simple, but no priorities/routing and weaker retry semantics); in-process `asyncio` tasks (rejected: lost on restart, no retry, no observability).

**Advantages:** mature; priorities + routing match our queue split; huge ops knowledge base; Redis is already mandated.
**Disadvantages:** another moving part (worker fleet + beat); Celery's own state is not durable (hence the MySQL mirror).
**Dependencies:** Redis.
**Risks:** broker loss → in-flight jobs lost; mitigated by MySQL job state + reaper re-enqueue (§20.5).
**Implementation complexity:** low-medium.

### 6.6 Frontend decision [PROPOSED]

**Proposed:** **React 19 + TypeScript + Vite** SPA for citizen and lawyer portals (role-gated routes in one app, shared component library), plus a **separate React admin app** (separate bundle, stricter CSP, IP-restricted route, MFA). A thin **static marketing site** (same Vite toolchain, prerendered) carries SEO/landing pages; the SPA handles everything authenticated.

**Why needed.** [MANDATE] React. SPA keeps the stack minimal (no server-rendering infra at launch); the citizen app is a logged-in product, not a public crawl target, so SSR buys little. Separating admin is a security decision (§22.3), not a technical one.

**Alternatives considered.** Next.js (App Router): would give SSR/ISR for landing pages and API routes; rejected as the *primary* choice because API routes would duplicate the FastAPI backend (two backends = two attack surfaces, two auth implementations) and the team gains little for a logged-in product. Next.js remains an acceptable swap if SEO demands grow (O-8/FR marketing).

**Advantages:** one framework skill; fast dev loop; generated TS API client from OpenAPI; component reuse across citizen/lawyer.
**Disadvantages:** no SSR (mitigated by static marketing site); client-side routing means the shell loads before content (fine for a logged-in app).
**Dependencies:** API (OpenAPI), i18n content.
**Risks:** bundle bloat (mitigated by route-level code-splitting); SEO (mitigated by static site).
**Implementation complexity:** low.

### 6.7 Database decision [PROPOSED, constrained by MANDATE]

**Proposed:** **MySQL 8.4 LTS**, InnoDB, `utf8mb4`/`utf8mb4_0900_ai_ci`, single instance at launch; SPATIAL indexes for geo search; FULLTEXT for keyword retrieval; native JSON for flexible metadata; Alembic-managed migrations; connection pooling via SQLAlchemy (pool_size 10, overflow 20 per API replica); read replica deferred (O-11).

**Why needed.** [MANDATE] MySQL. 8.4 LTS gives us everything the prior Postgres design relied on, minus pgvector: transactions (payments), JSON (metadata), CTEs/window functions (analytics), SPATIAL (lawyer geo — a *plus* vs Postgres-only tooling), and FULLTEXT (keyword RAG leg).

**Alternatives considered.** MariaDB (drop-in compatible, some 8.4 features absent — acceptable fallback if the team/host prefers); managed MySQL (RDS/Aurora/Cloud SQL) — **recommended for prod** if budget allows (§23.7), same schema; TiDB/MongoDB — [excluded by mandate].

**Advantages:** single transactional store; mature HA tooling (replication, binlog PITR); spatial + fulltext in-engine; cheap self-hosting.
**Disadvantages:** no built-in vector search (handled: keyword-first, vector deferred behind `RetrievalStore` — §7.6); JSON queries slower than Postgres on deep paths (we keep JSON shallow and denormalize hot fields into real columns); single-writer at launch (acceptable; replica path defined).
**Dependencies:** none.
**Risks:** schema drift across environments (mitigated: migrations run from scratch in CI on every PR — §23.5); JSON overuse (mitigated: lint rule — JSON only for truly flexible payloads).
**Implementation complexity:** low.

### 6.8 Redis decision [PROPOSED, constrained by MANDATE]

**Proposed:** **Redis 7** with AOF persistence (`appendfsync everysec`). Uses, strictly partitioned by key prefix:
- `sess:` — session records (30-day TTL, sliding)
- `cache:` — category trees, court lists, gazetteer, lawyer search results (short TTLs, cache-aside)
- `rl:` — rate-limit sliding windows (per user/IP, per endpoint class)
- `celery:` — broker/result namespaces
- `lock:` — distributed locks (beat singleton, backup job, folder-tree creation)
- `sse:` — pub/sub channels for job-progress fan-out

**Why needed.** [MANDATE] Redis for caching/sessions/coordination. It is the only stateful component besides MySQL, and every key it holds is **rebuildable** (sessions → re-login; caches → recompute; queue → re-enqueue from MySQL job state).

**Alternatives considered.** Postgres-backed sessions/queues (excluded — Postgres not in stack); Memcached (no TTL-rich data structures, no pub/sub, no locks); Redis Stack/RediSearch (adopted *optionally* later for the vector leg — §7.6).

**Advantages:** one small, fast, well-understood service; pub/sub gives SSE fan-out for free; locks solve beat-singleton and folder-creation races.
**Disadvantages:** memory-bound (keep it lean: maxmemory 2–4 GB, eviction `allkeys-lru` on cache namespace only); AOF replay time on restart (bounded by `everysec`).
**Dependencies:** none.
**Risks:** accidental durable-state creep (mitigated: key-prefix convention + review rule "if it's in Redis, prove it's rebuildable").
**Implementation complexity:** low.

### 6.9 Payment, notification, and edge decisions [PROPOSED]

| Area | Choice | Rationale / alternatives |
|------|--------|---------------------------|
| Payment gateway | **Razorpay** (orders + webhooks + refunds; UPI, cards, netbanking) | India-first, UPI strength, cheap; behind `PaymentProvider` interface so Stripe (FR) can be added without app changes. Alt: Cashfree (similar). |
| Email | Transactional provider (SES-class) via SMTP API; templates in code, versioned | Alt: Resend/Postmark. SMS/WhatsApp later (O-10) via MSG91/Twilight-class. |
| Edge/CDN/WAF | Cloudflare (free/Pro tier): DNS, TLS, WAF, basic bot filtering, static caching | Alt: self-terminated TLS + nginx (fine for dev/staging; prod benefits from WAF). |
| Object storage | **None** (zero-storage mandate) | Report PDFs are generated on demand and delivered via expiring signed URLs from a **short-lived temp store** (tmpfs/object bucket with 24 h lifecycle) — see §14.10. |

---

## 7. MySQL Database Architecture

### 7.1 Version and engine

- **MySQL 8.4 LTS** (or any 8.x LTS; schema avoids bleeding-edge features). [PROPOSED, A-1]
- Engine: **InnoDB** for every table (transactions, row locking, FK enforcement, crash safety).
- Character set: `utf8mb4`, collation `utf8mb4_0900_ai_ci` (correct Tamil/French/Devanagari handling; accent-insensitive ordering for display).
- Row format: `DYNAMIC` (default) — keeps large JSON/TEXT out of the 20-byte inline limit.
- Time zone: server `time_zone = '+00:00'`; **all timestamps stored UTC** (A-13). Column convention: `created_at DATETIME(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3)`, `updated_at DATETIME(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3) ON UPDATE CURRENT_TIMESTAMP(3)`.
- Naming: snake_case tables/columns; singular table names (`user`, `case`, `document`) — `case` is reserved, so the table is **`cases`**; others singular.

### 7.2 Identifier strategy

- **Primary keys:** surrogate `BIGINT UNSIGNED AUTO_INCREMENT` for all core tables (fast joins, compact indexes, no UUID index bloat). Exposed externally as **stable logical codes** stored in a unique column — the API never leaks auto-increment IDs. Cases carry the **standardized case number** `91-SS-D-YYMMDD-CCCC-NAME` (full specification §32; e.g. `91-TN-CIV-261230-0001-RENT-REFUND`); lawyers `LAW-00042`; payments `PAY-2026-0000123`.
- **Natural external IDs** (Google Drive file/folder IDs, Razorpay order/payment IDs, bar registration numbers) stored as `VARCHAR` with UNIQUE indexes — these are the integration keys.
- UUIDs: **not used** as PKs (index cost); optionally kept in a `uuid BINARY(16)` column only where an external system needs a random, non-sequential identifier (none at launch).
- Soft delete: **not** used for user-visible rows (legal data needs hard guarantees); instead, `status`/`is_active` columns + audit trail. Deletion of personal data is a real `DELETE` cascade (§22.7) with an audit record.

### 7.3 Transactions and consistency

- **Payment/subscription operations are single-transaction** invariants: e.g., "record payment + activate premium subscription + write audit row" commits atomically; webhook handlers are idempotent (unique constraint on `provider_event_id`) so at-least-once delivery never double-applies.
- Locking: `SELECT ... FOR UPDATE` only on the narrow hot rows (subscription rows during payment, case rows during status transition); default isolation `REPEATABLE READ` (InnoDB default) — no need for `READ COMMITTED` tuning at launch.
- Cross-module writes (e.g., case creation writes `cases` + `case_events` + `drive_folders` intent) happen in one transaction; the Drive folder *creation* itself is an async job (external call), so the DB records intent (`drive_folders.status = 'pending'`) and the worker flips it to `created` — the invariant "a case always has a folder row" holds from commit time.
- No distributed transactions: MySQL is the only transactional store; external effects (Drive, payments, email) are **eventual**, reconciled by idempotent workers/webhooks.

### 7.4 Connection pooling

- SQLAlchemy 2.0 pool per API process: `pool_size=10`, `max_overflow=20`, `pool_recycle=1800` (safety vs wait_timeout), `pool_pre_ping=True`.
- Workers: same settings; worker count × pool must stay under `max_connections` (default 151 → set to 300 in prod config; 2 API replicas × 30 + 4 workers × 30 + headroom).
- No ProxySQL at launch (unnecessary indirection); revisit only if >4 app processes coexist (O-11 territory).
- Every query is parameterized (ORM-generated); no string-built SQL anywhere (lint-enforced).

### 7.5 Migrations

- **Alembic**, one chain, forward-only in production (downgrades allowed in dev/staging).
- CI runs the **full chain from an empty database** on every PR (catches cumulative breakage early) plus the last 3 steps against a seeded snapshot (speed).
- Migration rules: no destructive changes without a two-phase rollout (expand → migrate data → contract); big table alterations use `ALGORITHM=INPLACE, LOCK=NONE` where supported; data backfills are separate, idempotent, chunked scripts (10k-row batches, resumable by cursor).
- Environment parity: dev/staging/prod all run the same migration binary; schema version is stamped in `system_settings` at boot and surfaced in `/healthz`.

### 7.6 Retrieval strategy (the pgvector replacement)

The prior design used pgvector for semantic search. With MySQL mandated, retrieval is **layered** behind a `RetrievalStore` interface:

| Leg | Store | Launch? | Notes |
|-----|-------|---------|-------|
| **Keyword** | MySQL **FULLTEXT** on `document_chunks.chunk_text` (default parser; Tamil text is space-delimited, so the default tokenizer works; `ngram` parser evaluated in Phase 4 benchmarks if recall suffers) | **Yes** | `MATCH ... AGAINST (? IN BOOLEAN MODE)`; case-scoped by `case_id` equality in the same WHERE clause — the case scope is the security boundary. |
| **Structured** | Plain indexed columns (dates, parties, amounts, doc types, page ranges) | **Yes** | Most "find the document" queries are structured; FULLTEXT is the fallback leg. |
| **Semantic (vector)** | **Redis Stack (RediSearch)** vectors, keyed per case, rebuilt from `document_chunks` by a backfill job — **or** a commercial embedding API + Redis | **Deferred (Phase 4+, benchmark-gated)** | Redis is already in the stack, so no new database; embeddings are derivable (rebuildable), so Redis volatility is acceptable. Adopt only if the 50-query × 4-language golden-set benchmark (§27.5) shows keyword recall is insufficient for the citizen use cases. |

**Why this is safe:** the product's retrieval needs (within-case document search, "what did we discuss yesterday", fact lookup) are dominated by structured + keyword queries; semantic search is a quality improvement, not a launch blocker. Deferring it removes the single largest stack risk (embedding model choice for Tamil) from the critical path.

### 7.7 Indexing strategy (global rules)

1. Every FK column is indexed (InnoDB does this implicitly for FKs, but explicit secondary indexes are added for composite access patterns).
2. Every query pattern in §21 has a named index; the schema doc (§8) lists them per table.
3. Unique constraints encode business rules (one active subscription per lawyer; one Drive connection per user+account; unique logical codes).
4. Covering indexes for the hot read paths (lawyer search: `(segment, is_active, premium_status, state_id, location_point)` + SPATIAL).
5. No indexes on TEXT/JSON columns except FULLTEXT/functional; JSON hot fields are promoted to real columns.
6. `EXPLAIN ANALYZE` review is part of the PR checklist for any new query touching >10k rows.

### 7.8 Backup and recovery

- **Logical:** nightly `mysqldump --single-transaction --routines --triggers` (compressed, encrypted at rest) → offsite object storage (separate account/region from the app host). Retention: 14 daily + 8 weekly + 12 monthly.
- **Physical/PITR:** binlogs enabled (`binlog_expire=30d`); point-in-time restore procedure documented and **drilled quarterly** (§27.7).
- **Targets (prod):** RPO ≤ 24 h (logical) / ≤ 1 h (with binlog PITR); RTO ≤ 4 h. [PROPOSED]
- **Restore drill:** automated job restores the latest dump into a scratch instance and runs the integrity suite (row counts, FK checks, sample query battery) — a failed drill pages the team.
- **Redis:** AOF `everysec`; Redis is **not** backed up separately (rebuildable — §6.8).
- **What is NOT backed up:** nothing sensitive is lost by losing Redis; temp processing dirs are never backed up (they're tmpfs).

### 7.9 Replication and high availability

- **Launch:** single MySQL instance (container with durable volume) + nightly offsite backup. This is deliberate: the Master Request forbids unnecessary distributed complexity (§4.1).
- **Trigger to add a read replica** (O-11): sustained primary CPU >60%, or p95 read latency >200 ms, or a business need for isolated analytics reads. Replica is async, read-only, used by: lawyer search, analytics/reporting, dashboard aggregates. App routing: `Session`-aware read/write splitting in the ORM layer.
- **Failover (Phase 7+):** promote replica + repoint DNS; semi-sync replication to bound divergence; automated promotion script (manual invocation at launch maturity).
- **Managed alternative:** if prod moves to managed MySQL (RDS/Aurora/Cloud SQL), replication/failover/backups become platform features — the schema and app code are unchanged. [PROPOSED]

### 7.10 Performance optimization (standing rules)

- Pagination: **keyset pagination** (`WHERE id > :last ORDER BY id LIMIT :n`) for all list endpoints — no `OFFSET` past page 1.
- N+1 elimination: ORM `joinedload`/`selectinload` for known graph shapes; the API client's generated types make missing-eager-load bugs visible in tests.
- Heavy aggregates (analytics) run on the replica or as scheduled materializations (`analytics_*` tables refreshed by beat), never on the primary request path.
- Slow query log on (>1 s) feeding the weekly review; p95 API latency budget 300 ms for reads, 800 ms for writes.
- Connection-level: `innodb_buffer_pool_size` ≈ 60–70 % of dedicated RAM; `tmp_table_size`/`max_heap_table_size` raised for analytics temp tables.

### 7.11 Database security

- Dedicated MySQL users, least privilege: `app_rw` (DML on app tables, no DDL), `migrator` (DDL, used only by CI/deploy), `readonly` (replicas/analytics), `backup` (LOCK TABLES / FLUSH). No shared `root` in app code.
- TLS required for all app↔DB connections (`ssl_mode=REQUIRED`); no remote root; `bind-address` internal only.
- Audit: MySQL general log OFF in prod; instead, **application-level audit** (`audit_logs`, §8.8) captures who/what/when for privileged actions; optional MySQL Enterprise/Audit plugin if a regulator demands DB-level logs (O-6).
- Secrets: DB credentials in environment secrets only; rotated on a 90-day calendar; rotation tested in staging first.
- Dev/staging isolation: separate instances, separate credentials, **synthetic data only** (M-14, §23.9).

### 7.12 Scaling strategy (summary)

| Phase | Trigger | Action |
|-------|---------|--------|
| Now | — | Single instance, vertical headroom (16 GB RAM class) |
| +1 | Read pressure (O-11) | Async read replica for search/analytics |
| +2 | Write pressure / HA need | Semi-sync replica + automated failover (or managed DB) |
| +3 | Data volume (chunks, audit) | Partition `document_chunks`/`audit_logs` by month (MySQL partitioning); archive policy (§22.7) |
| Never (launch) | — | Sharding, multi-region writes, distributed DBs — explicitly out of scope |

---

## 8. Complete MySQL Database Schema

### 8.0 Conventions and reading guide

- All tables: `ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci`.
- Every table lists: **purpose**, **columns** (name / type / null / notes), **PK**, **FKs**, **indexes**, **relationships**, and **example rows** (JSON).
- `created_at`/`updated_at` are on every table (omitted from column lists for brevity — see §7.1).
- Money: `DECIMAL(10,2)` (amounts) / `DECIMAL(12,2)` (aggregates) + `currency CHAR(3)` where multi-currency.
- Geo: `POINT` columns with `SRID 4326` (WGS84 lat/lng) + `SPATIAL` index where radius search is needed.
- Release tier per table: **[L]** launch (Phase 1–7), **[E]** later expansion, **[F]** future firm infrastructure, **[O]** optional improvement.
- Domain grouping: 8.1 Identity & users · 8.2 Cases & classification · 8.3 Google Drive · 8.4 AI processing & case memory · 8.5 Lawyers & gazetteer · 8.6 Courts · 8.7 Commercial · 8.8 Administration & operations · 8.9 ER diagram · 8.10 Release-tier matrix.

### 8.1 Identity & user domain

#### 8.1.1 `users` [L]

**Purpose.** One row per human identity on the platform (citizen, lawyer, admin). Lawyers are users with `role='lawyer'` (A-10); admins are users with `role='admin'`.

| Column | Type | Null | Notes |
|--------|------|------|-------|
| id | BIGINT UNSIGNED | NO | PK |
| logical_code | VARCHAR(16) | NO | `USR-000123`, unique, API-facing |
| email | VARCHAR(255) | NO | unique; login identifier |
| email_verified_at | DATETIME(3) | YES | NULL until verified |
| password_hash | VARCHAR(512) | YES | Argon2id; NULL for invite-only accounts (admins) |
| role | ENUM('citizen','lawyer','admin') | NO | default 'citizen'; single primary role at launch (firm roles arrive as new enum values in §24) |
| segment | ENUM('citizen','firm') | NO | default 'citizen' — **tenant axis for the future firm division** (D-6) |
| status | ENUM('active','suspended','deleted','invited') | NO | default 'active' |
| locale | VARCHAR(5) | NO | `en`, `ta`, `fr`, `hi` |
| mfa_enabled | TINYINT(1) | NO | default 0; required 1 for admins |
| last_login_at | DATETIME(3) | YES | |
| deleted_at | DATETIME(3) | YES | set on account deletion (§22.7); row kept as tombstone for audit FK integrity |

**PK:** `id`. **Unique:** `logical_code`, `email`. **Indexes:** `(role, status)`, `(segment, status)`.
**Relationships:** 1—1 `user_profiles`; 1—N `user_sessions`, `user_consents`, `drive_connections`, `subscriptions`; 1—1 `lawyers` (when role=lawyer).
**Example:**
```json
{ "logical_code": "USR-000042", "email": "meena@example.com", "role": "citizen",
  "segment": "citizen", "status": "active", "locale": "ta", "mfa_enabled": 0 }
```

#### 8.1.2 `user_profiles` [L]

**Purpose.** Display/contact profile, separated from `users` so identity changes (email reset) don't churn profile data and so firm staff profiles can extend the same shape later.

| Column | Type | Null | Notes |
|--------|------|------|-------|
| user_id | BIGINT UNSIGNED | NO | PK, FK→users.id |
| full_name | VARCHAR(120) | NO | |
| phone | VARCHAR(20) | YES | E.164; nullable (email-first) |
| phone_verified_at | DATETIME(3) | YES | |
| date_of_birth | DATE | YES | citizen only; used for age-gating, never displayed |
| preferred_language | VARCHAR(5) | NO | |
| home_state_id | BIGINT UNSIGNED | YES | FK→states.id |
| home_city_id | BIGINT UNSIGNED | YES | FK→cities.id |
| avatar_drive_file_id | VARCHAR(64) | YES | stored in the user's Drive (zero-storage applies to avatars too) |
| bio | TEXT | YES | |
| is_minor_guardian_consent | TINYINT(1) | NO | default 0 (guardian consent recorded for <18) |

**PK:** `user_id`. **FKs:** users, states, cities. **Example:**
```json
{ "user_id": 42, "full_name": "Meena Raman", "phone": "+919840012345",
  "preferred_language": "ta", "home_state_id": 63, "home_city_id": 1101 }
```

#### 8.1.3 `user_roles` [L]

**Purpose.** Fine-grained permission grants beyond the primary `users.role`. Launch uses it for: admin sub-roles (super_admin, ops, finance, support), and lawyer capability flags. Designed as the extension point for firm roles (§24).

| Column | Type | Null | Notes |
|--------|------|------|-------|
| id | BIGINT UNSIGNED | NO | PK |
| user_id | BIGINT UNSIGNED | NO | FK→users.id |
| role_code | VARCHAR(32) | NO | `citizen`, `lawyer`, `admin.super`, `admin.ops`, `admin.finance`, `admin.support`, `lawyer.verified` … |
| granted_by | BIGINT UNSIGNED | YES | FK→users.id (NULL = system) |
| granted_at | DATETIME(3) | NO | |
| revoked_at | DATETIME(3) | YES | soft revoke keeps history |

**PK:** `id`. **Unique:** `(user_id, role_code, granted_at)`. **Indexes:** `(role_code)`, `(user_id, revoked_at)`.
**Authorization model:** RBAC — the API dependency `require_role(*codes)` checks the *effective* role set (primary role ∪ active grants) per request; every check is logged to `audit_logs` for privileged actions.

#### 8.1.4 `user_sessions` [L]

**Purpose.** Server-side session records backing the cookie. The cookie holds only a random `session_id`; everything else lives here (MySQL) — Redis caches hot sessions for speed (§6.8). Revocation = row delete (immediate, all devices) or per-row.

| Column | Type | Null | Notes |
|--------|------|------|-------|
| session_id | CHAR(64) | NO | PK — CSPRNG hex (≥256 bits) |
| user_id | BIGINT UNSIGNED | NO | FK→users.id |
| ip_hash | CHAR(64) | YES | SHA-256 of client IP (privacy: no raw IPs at rest) |
| user_agent | VARCHAR(255) | YES | |
| device_label | VARCHAR(64) | YES | user-assigned ("Phone", "Laptop") |
| created_at | DATETIME(3) | NO | |
| last_seen_at | DATETIME(3) | NO | sliding expiry basis |
| expires_at | DATETIME(3) | NO | created + 30 d (citizen/lawyer), 12 h (admin) |
| revoked_at | DATETIME(3) | YES | |

**PK:** `session_id`. **Indexes:** `(user_id, expires_at)`, `(expires_at)` (reaper).
**Lifecycle:** created at login; `last_seen_at` refreshed on activity (throttled to 1/min); reaper (beat) purges expired rows nightly; "log out everywhere" = bulk revoke.

#### 8.1.5 `user_consents` [L] — mandatory terms & conditions (M-13)

**Purpose.** The auditable consent record. **No document upload or AI processing is permitted for a user/case lacking a current, un-withdrawn consent row** — enforced in the API layer (dependency `require_consent(purpose)`) and re-checked in workers.

| Column | Type | Null | Notes |
|--------|------|------|-------|
| id | BIGINT UNSIGNED | NO | PK |
| user_id | BIGINT UNSIGNED | NO | FK→users.id |
| terms_version | VARCHAR(16) | NO | e.g. `2026.12.29-1`; must equal `system_settings.terms_current_version` to be "current" |
| purpose | ENUM('platform_terms','ai_processing','drive_access','lawyer_contact','marketing') | NO | granular purposes; `platform_terms`+`ai_processing` are mandatory pre-upload |
| consented | TINYINT(1) | NO | 1 = accepted, 0 = withdrawn |
| consented_at | DATETIME(3) | NO | acceptance timestamp |
| withdrawn_at | DATETIME(3) | YES | withdrawal timestamp |
| channel | ENUM('checkbox','screen','email') | NO | how it was captured |
| ip_hash | CHAR(64) | YES | |
| terms_snapshot_url | VARCHAR(512) | YES | immutable copy of the accepted terms text (stored in Drive exports area or object store) — evidence of *what* was accepted |

**PK:** `id`. **Unique:** `(user_id, terms_version, purpose, consented_at)`. **Indexes:** `(user_id, purpose, consented)`.
**Withdrawal process (§22.6):** user toggles in Account → Privacy → a new row with `consented=0` is written (history preserved, never mutated); downstream effect: AI processing halts for that purpose, Drive access can be revoked; already-generated outputs are retained per retention policy unless the user requests deletion (§22.7).
**Audit:** every insert/withdrawal also writes an `audit_logs` row (actor, action, before/after).
**Example:**
```json
{ "user_id": 42, "terms_version": "2026.12.29-1", "purpose": "ai_processing",
  "consented": 1, "consented_at": "2026-12-30T09:14:02Z", "channel": "checkbox" }
```

#### 8.1.6 `email_verifications` [L]

| Column | Type | Null | Notes |
|--------|------|------|-------|
| id | BIGINT UNSIGNED | NO | PK |
| user_id | BIGINT UNSIGNED | NO | FK |
| purpose | ENUM('verify_email','password_reset','invite','mfa_setup') | NO | |
| token_hash | CHAR(64) | NO | SHA-256 of the emailed token (raw token never stored) |
| expires_at | DATETIME(3) | NO | 30 min (verify), 1 h (reset) |
| consumed_at | DATETIME(3) | YES | single-use |
| attempts | TINYINT | NO | default 0; lock at 5 |

**Indexes:** `(user_id, purpose, consumed_at)`. Rate-limited issuance (3/hour/user, Redis counter).

#### 8.1.7 `deletion_requests` [L]

**Purpose.** DPDP data-principal deletion workflow (§22.7): request → verification → grace period (14 d) → irreversible purge job → completion audit.

| Column | Type | Null | Notes |
|--------|------|------|-------|
| id | BIGINT UNSIGNED | NO | PK |
| user_id | BIGINT UNSIGNED | NO | FK |
| requested_at | DATETIME(3) | NO | |
| verified_at | DATETIME(3) | YES | identity re-verified before honoring |
| status | ENUM('pending','verified','grace','purging','completed','cancelled') | NO | |
| grace_end_at | DATETIME(3) | YES | |
| purged_at | DATETIME(3) | YES | |
| scope | ENUM('account_and_data','ai_outputs_only') | NO | |
| notes | TEXT | YES | admin notes |

**Indexes:** `(status, grace_end_at)` (beat sweep). The purge job deletes: user rows (tombstone kept), consents, sessions, drive connections (tokens destroyed), cases cascade (Drive folders/files deleted via API where authorized), payments (kept as financial records with user PII redacted — legal hold, §22.7).

#### 8.1.8 `auth_identities` [E]

**Purpose.** Reserved for future alternative login identities (phone OTP, social OAuth). One row per (user × provider × subject). **Not built at launch** (email + password only) — reserved so login extension needs no schema surgery and no user-id remapping.

| Column | Type | Null | Notes |
|--------|------|------|-------|
| id | BIGINT UNSIGNED | NO | PK |
| user_id | BIGINT UNSIGNED | NO | FK→users.id |
| provider | ENUM('email','phone_otp','google','apple') | NO | `email` rows are backfilled from `users.email` at adoption |
| subject | VARCHAR(255) | NO | provider-native identifier (email address / phone E.164 / oauth sub) |
| verified_at | DATETIME(3) | YES | |
| last_used_at | DATETIME(3) | YES | |
| created_at | DATETIME(3) | NO | |

**Unique:** `(provider, subject)`. **Indexes:** `(user_id, provider)`.

### 8.2 Cases & classification domain

#### 8.2.1 `case_divisions` [L] — main divisions (M-9)

**Purpose.** Top-level legal divisions. Seeded with **Civil** and **Criminal**; admin-extensible (e.g., "Constitutional", "Tax") without code changes.

| Column | Type | Null | Notes |
|--------|------|------|-------|
| id | BIGINT UNSIGNED | NO | PK |
| code | VARCHAR(32) | NO | `civil`, `criminal` — unique, stable slug |
| name | VARCHAR(80) | NO | display name (localized via `case_division_names`) |
| description | TEXT | YES | |
| sort_order | SMALLINT | NO | |
| is_active | TINYINT(1) | NO | |

**Seed:** `(1,'civil','Civil Case'), (2,'criminal','Criminal Case')`.

#### 8.2.2 `case_categories` [L] — subcategories (M-9)

**Purpose.** The configurable subcategory layer: Family, Labour, Consumer at launch; Property, Contract, Motor Accident, Employment, Consumer Complaints, Criminal Complaints, … added by admins. A category may belong to **one or multiple divisions** (via `case_category_divisions`) — e.g., *Family* spans Civil (custody, maintenance) and Criminal (cruelty/dowry offences); *Labour* spans Civil (wage recovery) and Criminal (offences under labour statutes). **No hardcoded assumption that every category belongs to both divisions.**

| Column | Type | Null | Notes |
|--------|------|------|-------|
| id | BIGINT UNSIGNED | NO | PK |
| code | VARCHAR(48) | NO | `family`, `labour`, `consumer`, `property`, `contract`, `motor_accident`, `employment`, `criminal_complaint` … |
| name | VARCHAR(120) | NO | |
| description | TEXT | YES | citizen-facing explanation |
| typical_documents | JSON | YES | `["police_fir","medical_report",…]` — drives the missing-doc checklist |
| playbook_id | BIGINT UNSIGNED | YES | FK→playbooks.id (per-category intake playbook, §8.4) |
| sort_order | SMALLINT | NO | |
| is_active | TINYINT(1) | NO | deactivation hides from new cases; existing cases unaffected |

**FKs:** playbooks (nullable). **Indexes:** `(is_active, sort_order)`, unique `code`.

#### 8.2.3 `case_category_divisions` [L] — many-to-many

| Column | Type | Null | Notes |
|--------|------|------|-------|
| category_id | BIGINT UNSIGNED | NO | PK(part 1), FK→case_categories.id |
| division_id | BIGINT UNSIGNED | NO | PK(part 2), FK→case_divisions.id |
| notes | VARCHAR(255) | YES | e.g. "Criminal limb: cruelty offences under IPC/BNS" |

**PK:** `(category_id, division_id)`. **Seed:** family→(civil, criminal); labour→(civil, criminal); consumer→(civil) [+criminal optional, admin-set].

#### 8.2.4 `case_subcategories` [L] — finer granularity under a category

**Purpose.** Optional second level (e.g., under *Property*: `mutation_dispute`, `encroachment`, `partition`, `tenancy`). Nullable on cases; purely organizational + improves lawyer matching.

| Column | Type | Null | Notes |
|--------|------|------|-------|
| id | BIGINT UNSIGNED | NO | PK |
| category_id | BIGINT UNSIGNED | NO | FK→case_categories.id |
| parent_id | BIGINT UNSIGNED | YES | self-FK for deeper nesting (depth ≤ 3 enforced in app) |
| code | VARCHAR(48) | NO | unique within category |
| name | VARCHAR(120) | NO | |
| is_active | TINYINT(1) | NO | |

**Indexes:** `(category_id, parent_id)`, unique `(category_id, code)`.

#### 8.2.5 `case_statuses` [L] — workflow states

**Purpose.** Named, ordered statuses (admin-managed set; the *assignment* of a status to a case is in `cases.status_id`).

| Column | Type | Null | Notes |
|--------|------|------|-------|
| id | SMALLINT UNSIGNED | NO | PK |
| code | VARCHAR(32) | NO | `draft`, `documents_pending`, `ai_processing`, `prepared`, `report_ready`, `lawyer_engaged`, `in_court`, `closed`, `archived` |
| name | VARCHAR(80) | NO | |
| sort_order | SMALLINT | NO | |
| is_terminal | TINYINT(1) | NO | terminal statuses restrict transitions |

**Transition matrix** (enforced in service layer, versioned in code, not DB): `draft→documents_pending→ai_processing→prepared→report_ready→lawyer_engaged→in_court→closed`; any non-terminal → `archived` (admin); backward moves only via explicit "reopen" event.

#### 8.2.6 `cases` [L] — the core entity

**Purpose.** One legal matter owned by one user. Carries classification, court association, status, and the Drive folder anchor.

| Column | Type | Null | Notes |
|--------|------|------|-------|
| id | BIGINT UNSIGNED | NO | PK |
| case_number | VARCHAR(80) | NO | **standardized case number** `91-SS-D-YYMMDD-CCCC-NAME` (§32) — unique, immutable, shown to users; also the Drive case-folder name (§9.4) |
| state_code | CHAR(2) | NO | state code in the case number (e.g. `TN`) — validated against `states.code` |
| division_code | VARCHAR(3) | NO | division code in the case number (`CIV`/`CRI`, §32.2) — validated against `case_divisions.code` |
| case_seq | SMALLINT UNSIGNED | NO | daily sequence 0001–9999 in the case number (§32.4) |
| name_slug | VARCHAR(40) | NO | normalized case name in the case number (§32.6) |
| user_id | BIGINT UNSIGNED | NO | FK→users.id (owner) |
| title | VARCHAR(200) | NO | citizen's own words ("My rent deposit dispute") |
| summary | TEXT | YES | citizen-provided summary |
| division_id | BIGINT UNSIGNED | NO | FK→case_divisions.id (selected at creation from the category's divisions) |
| category_id | BIGINT UNSIGNED | NO | FK→case_categories.id |
| subcategory_id | BIGINT UNSIGNED | YES | FK→case_subcategories.id |
| status_id | SMALLINT UNSIGNED | NO | FK→case_statuses.id, default `draft` |
| court_id | BIGINT UNSIGNED | YES | FK→courts.id (primary court; nullable until known) |
| drive_folder_id | VARCHAR(64) | YES | Google Drive **folder ID** of the case root (stable ID, not path — §9.4) |
| drive_connection_id | BIGINT UNSIGNED | NO | FK→drive_connections.id (which Google account hosts this case) |
| language_primary | VARCHAR(5) | NO | dominant document language (`ta`/`en`/…) |
| created_by | BIGINT UNSIGNED | NO | FK→users.id (usually = user_id) |
| opened_at | DATETIME(3) | NO | |
| closed_at | DATETIME(3) | YES | |

**PK:** `id`. **Unique:** `case_number`. **Indexes:** `(user_id, status_id)`, `(user_id, opened_at DESC)`, `(category_id, status_id)`, `(court_id)`, `(drive_folder_id)`, `(state_code, division_code, opened_at)`.
**Relationships:** owner `users`; 1—N `case_participants`, `case_events`, `case_court_assignments`, `drive_documents`, `conversation_sessions`, `facts`, `ai_summaries`, `deadlines`, `reports`.
**Example:**
```json
{ "case_number": "91-TN-CIV-261230-0001-RENT-REFUND", "state_code": "TN", "division_code": "CIV",
  "case_seq": 1, "name_slug": "RENT-REFUND", "user_id": 42, "title": "Rent deposit refund dispute",
  "division_id": 1, "category_id": 4, "subcategory_id": 11, "status_id": 4,
  "court_id": 3107, "drive_folder_id": "1AbCdEf…", "drive_connection_id": 7,
  "language_primary": "ta" }
```

#### 8.2.7 `case_participants` [L]

**Purpose.** Parties to the case (opposing party, witnesses, third parties) — structured, searchable, and the source of "who is involved" in reports. Not platform users (they never log in).

| Column | Type | Null | Notes |
|--------|------|------|-------|
| id | BIGINT UNSIGNED | NO | PK |
| case_id | BIGINT UNSIGNED | NO | FK→cases.id |
| party_role | ENUM('applicant','respondent','witness','third_party','legal_representative') | NO | |
| name | VARCHAR(160) | NO | |
| relation_note | VARCHAR(255) | YES | "landlord", "driver" |
| contact_hint | VARCHAR(120) | YES | deliberately loose (no full PII unless the citizen supplies it) |
| source_doc_id | BIGINT UNSIGNED | YES | FK→drive_documents.id (where this participant was identified) |
| confidence | DECIMAL(4,3) | YES | 0.000–1.000 (AI-extracted participants carry confidence) |

**Indexes:** `(case_id, party_role)`.

#### 8.2.8 `case_events` [L] — timeline backbone

**Purpose.** The case chronology: user actions, document events, AI milestones, court events, lawyer contacts. Powers the Timeline screen and "what happened when" queries.

| Column | Type | Null | Notes |
|--------|------|------|-------|
| id | BIGINT UNSIGNED | NO | PK |
| case_id | BIGINT UNSIGNED | NO | FK |
| event_type | VARCHAR(32) | NO | `case_created`, `doc_uploaded`, `ai_summary_generated`, `report_ready`, `court_hearing`, `lawyer_contacted`, `status_changed`, `consent_withdrawn` … |
| occurred_at | DATETIME(3) | NO | the real-world moment (may precede recording) |
| recorded_at | DATETIME(3) | NO | default now() |
| actor_type | ENUM('user','system','ai','lawyer','admin') | NO | |
| actor_id | BIGINT UNSIGNED | YES | user/lawyer id where applicable |
| summary | VARCHAR(500) | NO | human-readable, localized |
| detail | JSON | YES | structured payload (e.g. `{"to_status":"prepared"}`) |
| source_doc_id | BIGINT UNSIGNED | YES | FK→drive_documents.id (events derived from a document) |

**Indexes:** `(case_id, occurred_at DESC)` — the timeline query; `(event_type, occurred_at)` for analytics.
**Example:**
```json
{ "case_id": 123, "event_type": "ai_summary_generated", "occurred_at": "2026-12-30T11:02:00Z",
  "actor_type": "ai", "summary": "Case summary v2 generated from 14 documents" }
```

#### 8.2.9 `case_timelines` [L] — curated narrative timeline

**Purpose.** Distinct from raw events: a **curated, AI-assisted + human-edited** chronological narrative (the "chronology" the product sells). Rows are dated statements with source citations; the citizen can edit/add; AI proposes, human disposes.

| Column | Type | Null | Notes |
|--------|------|------|-------|
| id | BIGINT UNSIGNED | NO | PK |
| case_id | BIGINT UNSIGNED | NO | FK |
| occurred_on | DATE | NO | |
| statement | TEXT | NO | the narrative line |
| importance | TINYINT | NO | 1–5 (report weighting) |
| verified_by_user | TINYINT(1) | NO | default 0 — unverified timeline items are marked in reports |
| source_fact_ids | JSON | YES | `[12,15]` → facts.id (traceability) |
| source_doc_pages | JSON | YES | `[{"doc_id":7,"pages":[3,4]}]` |
| edited_by | BIGINT UNSIGNED | YES | FK→users.id |

**Indexes:** `(case_id, occurred_on)`. **Constraint (app-level):** every row must have ≥1 source fact or be user-authored (traceability rule B-8).

#### 8.2.10 `case_playbook_state` [L]

**Purpose.** Per-case progress against the category playbook (intake steps, required documents, checklist completion). Drives "case preparation progress" (M-12 citizen module) and the missing-doc register.

| Column | Type | Null | Notes |
|--------|------|------|-------|
| case_id | BIGINT UNSIGNED | NO | PK, FK→cases.id |
| playbook_id | BIGINT UNSIGNED | NO | FK→playbooks.id (pinned at case creation — version stability) |
| playbook_version | VARCHAR(16) | NO | |
| completed_steps | JSON | NO | `{"step_id": "completed_at"}` map |
| progress_pct | TINYINT | NO | denormalized (0–100) for dashboard |
| updated_at | DATETIME(3) | NO | |

**Example:** `{"case_id":123,"playbook_id":4,"playbook_version":"1.3.0","progress_pct":62}`.

#### 8.2.11 `missing_doc_register` [L]

**Purpose.** Documents the playbook expects but that are absent — the product's "you are missing X" feature.

| Column | Type | Null | Notes |
|--------|------|------|-------|
| id | BIGINT UNSIGNED | NO | PK |
| case_id | BIGINT UNSIGNED | NO | FK |
| expected_doc_type | VARCHAR(48) | NO | e.g. `rent_agreement`, `fir_copy` |
| reason_missing | VARCHAR(255) | YES | "not uploaded", "user says unavailable", "illegible — re-upload" |
| severity | ENUM('critical','important','optional') | NO | |
| status | ENUM('missing','provided','waived','obsolete') | NO | |
| detected_by | ENUM('playbook','ai','user') | NO | |
| resolved_at | DATETIME(3) | YES | |

**Indexes:** `(case_id, status)`.

#### 8.2.12 `case_number_sequences` [L] — daily sequence allocation

**Purpose.** Concurrency-safe daily counter behind the `CCCC` component of the case number (§32). One row per (date, state, division); the case-creation transaction increments it under row lock.

| Column | Type | Null | Notes |
|--------|------|------|-------|
| seq_date | DATE | NO | PK part — the case-number date (IST calendar day, §32.4) |
| state_code | CHAR(2) | NO | PK part |
| division_code | VARCHAR(3) | NO | PK part |
| last_seq | SMALLINT UNSIGNED | NO | default 0; next number = `last_seq + 1` |
| updated_at | DATETIME(3) | NO | ON UPDATE CURRENT_TIMESTAMP(3) |

**PK:** `(seq_date, state_code, division_code)`. **Overflow:** `last_seq` capped at 9999 — the 10001st case of a (day, state, division) raises `case.sequence_exhausted` (operational alert; practically unreachable at launch, §32.7).

#### 8.2.13 `case_status_history` [L] — status transition log

**Purpose.** Append-only record of every status change (audit + "when did it become X?" queries). Complements `case_events` (which logs *all* events); this table is the queryable status spine.

| Column | Type | Null | Notes |
|--------|------|------|-------|
| id | BIGINT UNSIGNED | NO | PK |
| case_id | BIGINT UNSIGNED | NO | FK→cases.id |
| from_status_id | SMALLINT UNSIGNED | YES | NULL for the initial `draft` |
| to_status_id | SMALLINT UNSIGNED | NO | FK→case_statuses.id |
| changed_by_type | ENUM('user','system','ai','admin') | NO | |
| changed_by_id | BIGINT UNSIGNED | YES | user/admin id where applicable |
| reason | VARCHAR(255) | YES | e.g. "all playbook steps complete", "admin reopen" |
| changed_at | DATETIME(3) | NO | default now() |

**Indexes:** `(case_id, changed_at DESC)`, `(to_status_id, changed_at)`.

### 8.3 Google Drive domain (zero-storage)

Design context: §9 (full operational spec). These tables store **references and metadata only — never document bytes** (M-4, A-15).

#### 8.3.1 `drive_connections` [L]

**Purpose.** One row per (user × Google account) OAuth grant. A user may connect **multiple** Google accounts (M-3.1 "multiple Google accounts"); each case pins one connection.

| Column | Type | Null | Notes |
|--------|------|------|-------|
| id | BIGINT UNSIGNED | NO | PK |
| user_id | BIGINT UNSIGNED | NO | FK→users.id |
| google_subject | VARCHAR(64) | NO | Google `sub` claim (stable account identifier) |
| account_email | VARCHAR(255) | YES | display only; may change if user renames |
| account_name | VARCHAR(120) | YES | |
| scope_level | ENUM('app_scoped','read_only_import') | NO | `drive.file` vs `drive.readonly` (§9.2) |
| status | ENUM('active','refresh_failed','revoked','disconnected') | NO | |
| root_folder_id | VARCHAR(64) | YES | the LegalLib root folder in this account |
| refresh_token_enc | VARBINARY(1024) | NO | AES-256-GCM ciphertext (§9.5) |
| token_nonce | VARBINARY(12) | NO | GCM nonce |
| token_key_version | SMALLINT | NO | envelope key version (§9.5) |
| access_expires_at | DATETIME(3) | YES | last known access-token expiry (informational; token itself NOT stored at rest — refreshed in-memory cache only) |
| last_valid_at | DATETIME(3) | YES | last successful API call |
| last_refresh_at | DATETIME(3) | YES | |
| revoked_at | DATETIME(3) | YES | |
| disconnect_reason | VARCHAR(64) | YES | `user_revoked`, `invalid_grant`, `manual` |

**PK:** `id`. **Unique:** `(user_id, google_subject)`. **Indexes:** `(status, last_valid_at)` (re-authorization sweep).
**Security:** `refresh_token_enc` is readable only by the app service account key; destruction on disconnect/deletion is a hard requirement (§22.7).

#### 8.3.2 `drive_folders` [L]

**Purpose.** The numbered folder tree (§9.4). **The `drive_id` (Google's opaque ID) is the identity; `path` is display-only and may be renamed by the user without breaking anything.**

| Column | Type | Null | Notes |
|--------|------|------|-------|
| id | BIGINT UNSIGNED | NO | PK |
| drive_id | VARCHAR(64) | NO | Google folder ID — unique |
| connection_id | BIGINT UNSIGNED | NO | FK→drive_connections.id |
| parent_id | BIGINT UNSIGNED | YES | self-FK (tree) |
| case_id | BIGINT UNSIGNED | YES | NULL for non-case folders (profile/evidence/exports) |
| slot_code | VARCHAR(80) | NO | the numbered slot: `10_cases`, `10_cases.<case_number>`, `10_cases.<case_number>.10_original_documents`, `20_profile_documents`, `30_additional_evidence`, `40_exports` (widened to carry the full standardized case number, §32) |
| name | VARCHAR(255) | NO | current display name (e.g. `10_Original_Documents`) |
| status | ENUM('pending','created','missing','error') | NO | `pending` until the worker creates it in Drive |
| created_in_drive_at | DATETIME(3) | YES | |
| last_checked_at | DATETIME(3) | YES | sync sweep |

**PK:** `id`. **Unique:** `drive_id`; unique `(connection_id, parent_id, slot_code)` (one folder per slot per parent). **Indexes:** `(case_id, slot_code)`.
**Invariant:** a `cases` row in status ≥ `documents_pending` must have a complete folder subtree (all slots `created`) — enforced by the folder-bootstrap job before any document job runs.

#### 8.3.3 `drive_documents` [L] — the document register

**Purpose.** One row per document the platform knows about. This is the **authoritative document metadata table**: everything the app displays about a document comes from here, not from Drive.

| Column | Type | Null | Notes |
|--------|------|------|-------|
| id | BIGINT UNSIGNED | NO | PK |
| drive_file_id | VARCHAR(64) | NO | Google file ID — unique |
| connection_id | BIGINT UNSIGNED | NO | FK |
| folder_id | BIGINT UNSIGNED | NO | FK→drive_folders.id (where it lives) |
| case_id | BIGINT UNSIGNED | YES | NULL for profile/evidence-area docs |
| logical_code | VARCHAR(20) | NO | `DOC-2026-0004561` |
| display_name | VARCHAR(255) | NO | name as in Drive (may be renamed) |
| mime_type | VARCHAR(128) | NO | `application/pdf`, `image/jpeg`, … |
| media_kind | ENUM('pdf','image','word','excel','ppt','audio','video','chat_export','other') | NO | normalized |
| size_bytes | BIGINT UNSIGNED | NO | |
| drive_md5 | VARCHAR(32) | YES | Google's md5Checksum (change detection) |
| sha256_local | CHAR(64) | YES | computed at processing time (integrity) |
| doc_type_code | VARCHAR(48) | YES | AI-classified type: `rent_agreement`, `fir`, `medical_bill`, `chat_export_whatsapp` … |
| doc_category | ENUM('evidence','legal','correspondence','financial','identity','media','other') | YES | the four-evidence-category model extended |
| language_detected | VARCHAR(5) | YES | `ta`, `en`, `ta+en` … |
| page_count | INT | YES | |
| is_scanned | TINYINT(1) | YES | heuristic + OCR outcome |
| quality_score | DECIMAL(4,3) | YES | extraction confidence 0–1 |
| needs_review | TINYINT(1) | NO | default 0; 1 = human review checkpoint (§14.9) |
| status | ENUM('registered','queued','processing','processed','failed','unavailable','trashed') | NO | |
| first_seen_at | DATETIME(3) | NO | |
| last_modified_in_drive_at | DATETIME(3) | YES | from Drive metadata |
| synced_at | DATETIME(3) | YES | last metadata sync |
| trashed_in_drive_at | DATETIME(3) | YES | |

**PK:** `id`. **Unique:** `drive_file_id`; unique `(case_id, logical_code)`. **Indexes:** `(case_id, status)`, `(folder_id)`, `(doc_type_code, case_id)`, `(status, first_seen_at)` (reaper).
**Example:**
```json
{ "drive_file_id": "1XyZ…", "case_id": 123, "logical_code": "DOC-2026-0004561",
  "display_name": "rent_agreement_2024.pdf", "mime_type": "application/pdf",
  "media_kind": "pdf", "size_bytes": 1843200, "doc_type_code": "rent_agreement",
  "language_detected": "en", "page_count": 12, "quality_score": 0.91,
  "status": "processed" }
```

#### 8.3.4 `document_versions` [L]

**Purpose.** When a user replaces a document (new PDF of the same logical document), the old file stays in Drive (user's choice) and a new version row is created; processing is re-run on the latest version. Keeps AI outputs attributable to the exact bytes analyzed.

| Column | Type | Null | Notes |
|--------|------|------|-------|
| id | BIGINT UNSIGNED | NO | PK |
| document_id | BIGINT UNSIGNED | NO | FK→drive_documents.id |
| drive_file_id | VARCHAR(64) | NO | the file for THIS version |
| version_no | SMALLINT UNSIGNED | NO | 1, 2, … |
| sha256_local | CHAR(64) | YES | |
| size_bytes | BIGINT UNSIGNED | NO | |
| is_current | TINYINT(1) | NO | exactly one per document (app-enforced) |
| replaced_at | DATETIME(3) | YES | |

**Unique:** `(document_id, version_no)`, `(document_id, drive_file_id)`.

#### 8.3.5 `drive_permissions` [L]

**Purpose.** Records who can see what inside the LegalLib Drive tree — supports (a) the platform's own access model (only the owning user + the app service), and (b) **future shared access** (e.g., a lawyer viewing a case folder with the user's explicit grant, O-5). Launch: rows exist only for the app's own service account; the table is the extension point.

| Column | Type | Null | Notes |
|--------|------|------|-------|
| id | BIGINT UNSIGNED | NO | PK |
| folder_id | BIGINT UNSIGNED | YES | FK (NULL ⇒ applies to a document) |
| document_id | BIGINT UNSIGNED | YES | FK |
| grantee_type | ENUM('app_service','user','lawyer','firm_staff') | NO | `firm_staff` reserved for §24 |
| grantee_id | BIGINT UNSIGNED | YES | user/lawyer id |
| permission | ENUM('view','comment','edit') | NO | |
| granted_by | BIGINT UNSIGNED | NO | FK→users.id |
| granted_at | DATETIME(3) | NO | |
| expires_at | DATETIME(3) | YES | grants can be time-boxed |
| revoked_at | DATETIME(3) | YES | |

**Indexes:** `(grantee_type, grantee_id, revoked_at)`. **Enforcement:** the API never exposes a Drive URL for a document unless the requesting user passes this check (plus ownership).

#### 8.3.6 `drive_sync_logs` [L]

**Purpose.** Audit of every sync/reconciliation operation: what was compared, what changed, what failed. Supports the "account recovery" story (§9.9): after reconnect, a full-tree rescan diffs Drive reality against these tables.

| Column | Type | Null | Notes |
|--------|------|------|-------|
| id | BIGINT UNSIGNED | NO | PK |
| connection_id | BIGINT UNSIGNED | NO | FK |
| case_id | BIGINT UNSIGNED | YES | NULL = whole-account sync |
| trigger | ENUM('scheduled','reconnect','manual','post_upload','post_delete') | NO | |
| started_at | DATETIME(3) | NO | |
| finished_at | DATETIME(3) | YES | |
| files_scanned | INT | YES | |
| files_added | INT | YES | |
| files_changed | INT | YES | |
| files_trashed | INT | YES | |
| errors | JSON | YES | `[{"drive_file_id":"…","error":"permissionDenied"}]` |
| status | ENUM('running','ok','partial','failed') | NO | |

**Indexes:** `(connection_id, started_at DESC)`, `(case_id, started_at DESC)`. Retention: 90 days hot, then archived (§22.7).

### 8.4 AI processing & case memory domain

Design context: §14 (pipeline) and §15 (persistent memory). These tables store **derived data only** — extracted text, facts, summaries, conversations — never original bytes (A-15).

#### 8.4.1 `ai_jobs` [L]

**Purpose.** Durable record of every AI/processing job (the MySQL mirror of Celery state — §20.5). Gives the UI honest progress, gives ops a requeue surface, gives audit a paper trail.

| Column | Type | Null | Notes |
|--------|------|------|-------|
| id | BIGINT UNSIGNED | NO | PK |
| job_key | VARCHAR(128) | NO | idempotency key: `{task}:{doc_or_case_id}:{attempt}` — unique |
| task_code | VARCHAR(48) | NO | `extract_text`, `ocr_run`, `classify_doc`, `extract_facts`, `generate_case_summary`, `render_report`, `embed_chunk` … |
| case_id | BIGINT UNSIGNED | YES | |
| document_id | BIGINT UNSIGNED | YES | |
| queue | VARCHAR(16) | NO | `extract`, `ai`, `sync`, `default` |
| status | ENUM('queued','running','succeeded','failed','cancelled','retrying') | NO | |
| attempts | TINYINT | NO | default 0 |
| max_attempts | TINYINT | NO | default 3 |
| error_code | VARCHAR(32) | YES | `ocr_low_confidence`, `model_timeout`, `drive_permission_denied` … |
| error_detail | TEXT | YES | sanitized (no document content in errors) |
| progress_pct | TINYINT | YES | live progress (also mirrored to Redis for SSE) |
| enqueued_at | DATETIME(3) | NO | |
| started_at | DATETIME(3) | YES | |
| finished_at | DATETIME(3) | YES | |
| model_task_id | BIGINT UNSIGNED | YES | FK→ai_tasks.id (which task definition ran) |
| cost_units | DECIMAL(10,4) | YES | token/cost accounting units (§14.11) |

**Unique:** `job_key`. **Indexes:** `(status, enqueued_at)`, `(case_id, finished_at DESC)`, `(document_id, status)`.

#### 8.4.2 `ai_tasks` [L] — the task catalog (registry)

**Purpose.** Versioned definitions of AI capabilities (the orchestration layer's registry, §6.4). Prompt templates live in code (version-controlled); this table records the *operational* definition so runs are reproducible and auditable.

| Column | Type | Null | Notes |
|--------|------|------|-------|
| id | BIGINT UNSIGNED | NO | PK |
| code | VARCHAR(48) | NO | `extract_facts`, `summarize_case`, `classify_document`, `answer_question` … |
| version | VARCHAR(16) | NO | semver; unique with code |
| prompt_template_ref | VARCHAR(128) | NO | code ref (module + template name + git sha) |
| output_schema_ref | VARCHAR(128) | NO | Pydantic schema ref |
| model_profile | VARCHAR(32) | NO | which configured provider/model (`citizen_default`, `fast`, `heavy`) |
| max_tokens | INT | NO | |
| temperature | DECIMAL(3,2) | NO | |
| citation_required | TINYINT(1) | NO | 1 = output must pass the citation gate |
| is_active | TINYINT(1) | NO | |

**Unique:** `(code, version)`. Cases pin the task version at run time (stable behavior per case — carried from prior design).

#### 8.4.3 `ai_calls` [L] — per-call ledger

**Purpose.** Every model invocation: tokens, latency, cost, task, model, outcome. Feeds the usage ledger (billing fairness), cost dashboards, and the eval gate.

| Column | Type | Null | Notes |
|--------|------|------|-------|
| id | BIGINT UNSIGNED | NO | PK |
| job_id | BIGINT UNSIGNED | YES | FK→ai_jobs.id |
| user_id | BIGINT UNSIGNED | NO | FK (attribution) |
| segment | ENUM('citizen','firm') | NO | default 'citizen' |
| task_code | VARCHAR(48) | NO | |
| task_version | VARCHAR(16) | NO | |
| model_name | VARCHAR(64) | NO | |
| endpoint_profile | VARCHAR(32) | NO | |
| prompt_tokens | INT | NO | |
| completion_tokens | INT | NO | |
| latency_ms | INT | NO | |
| outcome | ENUM('ok','gate_rejected','error','timeout') | NO | |
| cost_units | DECIMAL(10,4) | NO | |
| called_at | DATETIME(3) | NO | |

**Indexes:** `(user_id, called_at)`, `(called_at)` (monthly partition candidate), `(outcome, called_at)`.

#### 8.4.4 `document_chunks` [L]

**Purpose.** The extracted-text index: page-aware chunks of each document version. Source of FULLTEXT search (§7.6) and the (deferred) vector leg. **This is derived text, not the original file** — retention follows the case (O-4).

| Column | Type | Null | Notes |
|--------|------|------|-------|
| id | BIGINT UNSIGNED | NO | PK |
| document_id | BIGINT UNSIGNED | NO | FK→drive_documents.id |
| version_id | BIGINT UNSIGNED | NO | FK→document_versions.id |
| seq | INT | NO | chunk order |
| page_start | INT | YES | 1-based; NULL for non-paged media |
| page_end | INT | YES | |
| chunk_text | MEDIUMTEXT | NO | extracted text (≤ ~2048 chars) |
| char_count | INT | NO | |
| embedding_ref | VARCHAR(128) | YES | Redis Stack key (when vector leg active) |
| embedding_model | VARCHAR(64) | YES | model_version tag for backfills |
| created_at | DATETIME(3) | NO | |

**PK:** `id`. **Unique:** `(version_id, seq)`. **FULLTEXT:** `FULLTEXT(chunk_text)` (parser choice per §7.6). **Indexes:** `(document_id, seq)`.
**Query shape (keyword, case-scoped):**
```sql
SELECT c.id, c.page_start, c.page_end,
       MATCH(c.chunk_text) AGAINST (:q IN BOOLEAN MODE) AS score
FROM document_chunks c
JOIN drive_documents d ON d.id = c.document_id
WHERE d.case_id = :case_id
  AND MATCH(c.chunk_text) AGAINST (:q IN BOOLEAN MODE)
ORDER BY score DESC LIMIT 20;
```

#### 8.4.5 `extraction_runs` [L]

**Purpose.** Per-document-version extraction provenance: which extractor produced the text, quality metrics, OCR engine + language, timings. Drives the "needs review" flag and re-extraction decisions.

| Column | Type | Null | Notes |
|--------|------|------|-------|
| id | BIGINT UNSIGNED | NO | PK |
| document_id | BIGINT UNSIGNED | NO | FK |
| version_id | BIGINT UNSIGNED | NO | FK |
| extractor | VARCHAR(32) | NO | `pymupdf_native`, `paddleocr_v5`, `tess_tam`, `docx_parser`, `ffmpeg_stt` … |
| ocr_engine | VARCHAR(32) | YES | |
| ocr_languages | VARCHAR(16) | YES | `ta,en` |
| quality_score | DECIMAL(4,3) | YES | |
| pages_total | INT | YES | |
| pages_ok | INT | YES | |
| pages_degraded | JSON | YES | `[3,7]` — pages with low-confidence extraction |
| duration_ms | INT | YES | |
| status | ENUM('ok','partial','failed') | NO | |
| run_at | DATETIME(3) | NO | |

**Indexes:** `(document_id, version_id, run_at DESC)`.

#### 8.4.6 `extracted_metadata` [L]

**Purpose.** Structured facts pulled from a document: dates, parties, amounts, places, reference numbers — the machine-readable layer reports and search build on.

| Column | Type | Null | Notes |
|--------|------|------|-------|
| id | BIGINT UNSIGNED | NO | PK |
| document_id | BIGINT UNSIGNED | NO | FK |
| version_id | BIGINT UNSIGNED | NO | FK |
| meta_key | VARCHAR(48) | NO | `date_signed`, `party_a`, `amount_inr`, `place`, `fir_number`, `vehicle_no` … |
| meta_value | VARCHAR(512) | NO | normalized where possible (dates ISO, amounts numeric) |
| value_type | ENUM('date','money','name','place','id_number','text','enum') | NO | |
| currency | CHAR(3) | YES | for money |
| page_ref | INT | YES | |
| confidence | DECIMAL(4,3) | YES | |
| source_span | VARCHAR(255) | YES | short verbatim snippet (≤255 chars) for citation display — **not** full text |

**Indexes:** `(document_id, meta_key)`, `(meta_key, meta_value(64))` (prefix — for "find all docs mentioning FIR 123/2026").

#### 8.4.7 `document_analysis` [L]

**Purpose.** The per-document AI assessment: classification rationale, relevance to the case, risk flags, suggested timeline entries, open questions. This is what the "Document" screen shows.

| Column | Type | Null | Notes |
|--------|------|------|-------|
| id | BIGINT UNSIGNED | NO | PK |
| document_id | BIGINT UNSIGNED | NO | FK (unique) |
| version_id | BIGINT UNSIGNED | NO | FK |
| doc_type_code | VARCHAR(48) | YES | final classification (mirrors drive_documents when accepted) |
| classification_confidence | DECIMAL(4,3) | YES | |
| case_relevance | ENUM('core','supporting','tangential','irrelevant') | YES | |
| summary_short | VARCHAR(500) | YES | 1–2 sentences |
| key_points | JSON | YES | `["Deposit of ₹50,000 mentioned (p.2)", …]` with page refs |
| risk_flags | JSON | YES | `["unsigned_copy","date_discrepancy"]` |
| suggested_timeline | JSON | YES | `[{date, statement, pages}]` proposals |
| open_questions | JSON | YES | `["Who signed for the landlord?"]` |
| needs_review | TINYINT(1) | NO | |
| reviewed_by | BIGINT UNSIGNED | YES | FK→users.id (citizen or admin) |
| reviewed_at | DATETIME(3) | YES | |
| review_note | VARCHAR(500) | YES | |
| task_version | VARCHAR(16) | NO | which ai_tasks version produced this |
| generated_at | DATETIME(3) | NO | |

**Unique:** `document_id` (latest analysis; history in `processing_history`).

#### 8.4.8 `facts` [L] — the trust core (B-8)

**Purpose.** Atomic, citable facts about the case. Every AI claim in a summary/report/timeline must resolve to one or more fact rows; every fact row must resolve to source documents/pages. This two-way traceability is the product's differentiator.

| Column | Type | Null | Notes |
|--------|------|------|-------|
| id | BIGINT UNSIGNED | NO | PK |
| case_id | BIGINT UNSIGNED | NO | FK |
| statement | TEXT | NO | the fact, in plain language |
| fact_type | ENUM('event','party','amount','date','place','legal_position','dispute_point','other') | NO | |
| occurred_on | DATE | YES | for event facts |
| amount | DECIMAL(12,2) | YES | |
| currency | CHAR(3) | YES | |
| status | ENUM('proposed','confirmed','disputed','corrected','superseded') | NO | default 'proposed' (AI) → 'confirmed' (user) |
| confidence | DECIMAL(4,3) | YES | |
| source_doc_ids | JSON | NO | `[7,12]` — ≥1 required (app-enforced) |
| source_pages | JSON | YES | `[{"doc_id":7,"pages":[2]}]` |
| created_by | ENUM('ai','user','lawyer') | NO | |
| created_by_user | BIGINT UNSIGNED | YES | FK |
| confirmed_at | DATETIME(3) | YES | |

**Indexes:** `(case_id, status)`, `(case_id, fact_type, occurred_on)`.
**Integrity rule (enforced in service layer + nightly audit job):** no `facts` row with empty `source_doc_ids`; no fact referencing a document not in the case.

#### 8.4.9 `fact_conflicts` [L]

**Purpose.** When two documents disagree (different dates, amounts, names), the conflict is recorded, surfaced to the user, and resolved explicitly — never silently averaged away.

| Column | Type | Null | Notes |
|--------|------|------|-------|
| id | BIGINT UNSIGNED | NO | PK |
| case_id | BIGINT UNSIGNED | NO | FK |
| fact_a_id | BIGINT UNSIGNED | NO | FK→facts.id |
| fact_b_id | BIGINT UNSIGNED | NO | FK→facts.id |
| conflict_type | ENUM('date','amount','identity','event_description','other') | NO | |
| description | VARCHAR(500) | NO | "Agreement says ₹50,000 (p.2); receipt says ₹45,000 (p.1)" |
| resolution | ENUM('unresolved','a_wins','b_wins','both_kept','merged') | NO | default 'unresolved' |
| resolved_by | BIGINT UNSIGNED | YES | FK→users.id |
| resolved_at | DATETIME(3) | YES | |
| resolution_note | VARCHAR(500) | YES | |

**Indexes:** `(case_id, resolution)`.

#### 8.4.10 `fact_corrections` [L]

**Purpose.** Append-only correction log: when a user (or lawyer) corrects a fact, the original fact row is marked `corrected`/`superseded` and a new row is created; this table records the why and the who.

| Column | Type | Null | Notes |
|--------|------|------|-------|
| id | BIGINT UNSIGNED | NO | PK |
| case_id | BIGINT UNSIGNED | NO | FK |
| original_fact_id | BIGINT UNSIGNED | NO | FK |
| corrected_fact_id | BIGINT UNSIGNED | YES | FK (NULL if the fact was deleted) |
| corrected_by | BIGINT UNSIGNED | NO | FK→users.id |
| reason | VARCHAR(500) | YES | |
| corrected_at | DATETIME(3) | NO | |

#### 8.4.11 `ai_summaries` [L]

**Purpose.** Generated summaries at multiple granularities: per-document, per-case, per-topic. Versioned; the dashboard always shows the latest *accepted* summary; older versions retained for audit.

| Column | Type | Null | Notes |
|--------|------|------|-------|
| id | BIGINT UNSIGNED | NO | PK |
| case_id | BIGINT UNSIGNED | NO | FK |
| scope | ENUM('case','document','topic','timeline') | NO | |
| scope_ref_id | BIGINT UNSIGNED | YES | document_id / topic id (NULL for case scope) |
| version | SMALLINT UNSIGNED | NO | per (case, scope, scope_ref) |
| summary_text | MEDIUMTEXT | NO | |
| citations | JSON | NO | `[{fact_id, doc_id, pages:[2,3]}]` — mandatory, gate-validated |
| confidence | DECIMAL(4,3) | YES | |
| disclaimer_tag | VARCHAR(32) | NO | `ai_generated_not_legal_advice` (always present) |
| status | ENUM('generated','accepted','superseded','rejected') | NO | |
| task_version | VARCHAR(16) | NO | |
| generated_at | DATETIME(3) | NO | |
| accepted_by | BIGINT UNSIGNED | YES | FK→users.id |

**Indexes:** `(case_id, scope, scope_ref_id, version)`, `(status, generated_at)`.

#### 8.4.12 `conversation_sessions` [L]

**Purpose.** A conversation thread within a case (the "AI Case Assistant" chat). Sessions are the unit of persistent memory (§15): each has a rolling summary that lets the next session start with context.

| Column | Type | Null | Notes |
|--------|------|------|-------|
| id | BIGINT UNSIGNED | NO | PK |
| case_id | BIGINT UNSIGNED | NO | FK |
| user_id | BIGINT UNSIGNED | NO | FK |
| title | VARCHAR(200) | YES | auto from first message |
| started_at | DATETIME(3) | NO | |
| ended_at | DATETIME(3) | YES | |
| rolling_summary | MEDIUMTEXT | YES | compressed context carried forward (§15.3) |
| rolling_summary_version | SMALLINT | NO | default 0 |
| message_count | INT | NO | denormalized |
| token_budget_used | INT | YES | |

**Indexes:** `(case_id, started_at DESC)`, `(user_id, started_at DESC)`.

#### 8.4.13 `conversation_messages` [L]

**Purpose.** The message history. Stores the **text** of messages (user + assistant) — this is derived conversational data, not document bytes. Assistant messages carry citations and the task version that produced them.

| Column | Type | Null | Notes |
|--------|------|------|-------|
| id | BIGINT UNSIGNED | NO | PK |
| session_id | BIGINT UNSIGNED | NO | FK |
| case_id | BIGINT UNSIGNED | NO | FK (denormalized for case-scoped queries) |
| role | ENUM('user','assistant','system','tool') | NO | |
| content | MEDIUMTEXT | NO | |
| citations | JSON | YES | assistant only |
| task_code | VARCHAR(48) | YES | assistant only |
| task_version | VARCHAR(16) | YES | |
| model_name | VARCHAR(64) | YES | |
| feedback | ENUM('helpful','not_helpful','wrong_fact') | YES | user thumbs |
| created_at | DATETIME(3) | NO | |

**Indexes:** `(session_id, id)` (natural order), `(case_id, created_at)` ("what did we discuss yesterday" query), FULLTEXT(`content`) optional [O].

#### 8.4.14 `processing_history` [L]

**Purpose.** Append-only log of every processing action on a document (extraction, OCR, classification, analysis, re-runs) — the "processing history" screen and the audit trail for "why does this document show X?".

| Column | Type | Null | Notes |
|--------|------|------|-------|
| id | BIGINT UNSIGNED | NO | PK |
| document_id | BIGINT UNSIGNED | NO | FK |
| job_id | BIGINT UNSIGNED | YES | FK→ai_jobs.id |
| action | VARCHAR(32) | NO | `downloaded`, `extracted`, `ocr_completed`, `classified`, `analyzed`, `temp_discarded` … |
| outcome | ENUM('ok','partial','failed','skipped') | NO | |
| detail | JSON | YES | sanitized metrics (never content) |
| occurred_at | DATETIME(3) | NO | |

**Indexes:** `(document_id, occurred_at DESC)`. Retention: with the case; purged on deletion.

#### 8.4.15 `reports` [L] + `report_versions` [L]

**Purpose.** The sellable artifact: the professional case-file report. `reports` = the report entity (case, tier, status); `report_versions` = rendered versions (PDF generated on demand, stored in the short-lived temp store with expiring URL — §14.10; the *content* is in MySQL as structured sections).

`reports`:

| Column | Type | Null | Notes |
|--------|------|------|-------|
| id | BIGINT UNSIGNED | NO | PK |
| case_id | BIGINT UNSIGNED | NO | FK (unique) |
| tier_code | VARCHAR(16) | NO | `free`, `s`, `m`, `l`, `xl` (B-4) |
| status | ENUM('building','ready','delivered','expired') | NO | |
| sections | JSON | NO | structured report content (chronology, facts, issues, law pointers, missing docs) |
| disclaimer_block | TEXT | NO | mandatory |
| created_at / delivered_at | DATETIME(3) | NO / YES | |

`report_versions`:

| Column | Type | Null | Notes |
|--------|------|------|-------|
| id | BIGINT UNSIGNED | NO | PK |
| report_id | BIGINT UNSIGNED | NO | FK |
| version | SMALLINT | NO | |
| content_snapshot | JSON | NO | immutable snapshot of `sections` at render time |
| pdf_temp_ref | VARCHAR(128) | YES | temp-store key (24 h expiry) |
| pdf_sha256 | CHAR(64) | YES | integrity |
| rendered_at | DATETIME(3) | NO | |

**Billing linkage:** `payments.reference_kind='report'`, `reference_id=reports.id`.

#### 8.4.16 `deadlines` [L] + `deadline_rules` [L]

**Purpose.** Deadline tracking (limitation periods, filing windows, hearing dates). **Computed by deterministic rules in code, never by the model** (carried from prior design — the model may *explain* a deadline, never *compute* one).

`deadline_rules`:

| Column | Type | Null | Notes |
|--------|------|------|-------|
| id | BIGINT UNSIGNED | NO | PK |
| rule_code | VARCHAR(48) | NO | `limitation_defamation`, `filing_consumer_commission` … |
| case_category_id | BIGINT UNSIGNED | YES | FK (NULL = general) |
| jurisdiction_code | VARCHAR(16) | NO | `in_general`, `in_tn`, `fr_general` … |
| trigger_event | VARCHAR(48) | NO | `cause_of_action_arose`, `fir_registered` … |
| period_days | INT | YES | |
| period_months | INT | YES | |
| citation | VARCHAR(255) | NO | the statutory citation (transparency) |
| rule_version | VARCHAR(16) | NO | |
| is_active | TINYINT(1) | NO | |

`deadlines`:

| Column | Type | Null | Notes |
|--------|------|------|-------|
| id | BIGINT UNSIGNED | NO | PK |
| case_id | BIGINT UNSIGNED | NO | FK |
| rule_id | BIGINT UNSIGNED | YES | FK (NULL = manually entered) |
| title | VARCHAR(200) | NO | |
| due_on | DATE | NO | |
| basis_date | DATE | YES | the trigger date |
| status | ENUM('open','extended','missed','met','void') | NO | |
| source | ENUM('rule','ai_suggested','user','lawyer') | NO | |
| notes | VARCHAR(500) | YES | |

**Indexes:** `(case_id, due_on)`, `(due_on, status)` (global "expiring soon" sweep).

#### 8.4.17 `legal_refs` [L]

**Purpose.** Statutes, sections, and case-law pointers the platform cites in reports/summaries. Versioned + `retrieved_at` so staleness is detectable (Kanoon-class sources per the accessibility report).

| Column | Type | Null | Notes |
|--------|------|------|-------|
| id | BIGINT UNSIGNED | NO | PK |
| ref_type | ENUM('statute','section','judgment','rule','scheme') | NO | |
| citation | VARCHAR(255) | NO | "Bharatiya Nagarik Suraksha Sanhita §35" |
| title | VARCHAR(255) | NO | |
| jurisdiction | VARCHAR(16) | NO | `in`, `fr` … |
| summary | TEXT | YES | plain-language gist |
| url | VARCHAR(512) | YES | source URL |
| version | VARCHAR(16) | YES | amendment/version |
| retrieved_at | DATETIME(3) | YES | |
| is_active | TINYINT(1) | NO | |

**Indexes:** unique `(ref_type, citation, jurisdiction)`, FULLTEXT(`title, citation`) [O].

#### 8.4.18 `playbooks` [L] + `playbook_steps` [L]

**Purpose.** Per-category intake playbooks: the ordered steps ("take photos of the scene", "get the FIR copy", "collect hospital bills") with the "First 10 Minutes" guided-intake content for accident/medical cases (B-1 product description). Cases pin a playbook version at creation.

`playbooks`: `id`, `category_id` (FK, unique), `version` (VARCHAR), `name`, `is_active`, `created_at` — unique `(category_id, version)`.
`playbook_steps`: `id`, `playbook_id` (FK), `seq` (SMALLINT), `title`, `body` (TEXT), `doc_type_expected` (VARCHAR, nullable — links to missing_doc_register), `is_critical` (TINYINT), unique `(playbook_id, seq)`.

#### 8.4.19 `case_pending_actions` [L] — questions & pending actions

**Purpose.** The case's open-loop register: questions the AI or user raised, follow-ups, pending actions ("collect FIR copy", "confirm hospital discharge date"). Feeds the dashboard "next action", the report's open-items section, and the chat's context assembly (§15.3). Distinct from `missing_doc_register` (missing *documents*) and `deadlines` (dated obligations).

| Column | Type | Null | Notes |
|--------|------|------|-------|
| id | BIGINT UNSIGNED | NO | PK |
| case_id | BIGINT UNSIGNED | NO | FK→cases.id |
| kind | ENUM('question','action','follow_up') | NO | |
| raised_by | ENUM('ai','user','lawyer','admin') | NO | |
| text | VARCHAR(500) | NO | |
| status | ENUM('open','in_progress','done','dismissed') | NO | default `open` |
| due_on | DATE | YES | |
| source_doc_id | BIGINT UNSIGNED | YES | FK→drive_documents.id |
| source_fact_ids | JSON | YES | `[12,15]` → facts.id (traceability) |
| resolved_at | DATETIME(3) | YES | |
| resolved_note | VARCHAR(500) | YES | |
| created_at | DATETIME(3) | NO | |
| updated_at | DATETIME(3) | NO | ON UPDATE |

**Indexes:** `(case_id, status, created_at DESC)` (dashboard), `(due_on, status)` (reminders).

### 8.5 Lawyers & gazetteer domain

Design context: §12 (registration) and §13 (recommendation engine).

#### 8.5.1 `states` [L] — gazetteer level 1

| Column | Type | Null | Notes |
|--------|------|------|-------|
| id | BIGINT UNSIGNED | NO | PK |
| iso_code | VARCHAR(8) | NO | `IN-TN`, `FR-75` … unique |
| name | VARCHAR(120) | NO | |
| country_code | CHAR(2) | NO | `IN`, `FR` |
| centroid_point | POINT SRID 4326 | YES | for coarse relevance |
| is_active | TINYINT(1) | NO | |

**Seed:** 28 Indian states + 8 UTs + France (regions later). **Indexes:** SPATIAL(`centroid_point`).

#### 8.5.2 `districts` [L]

| Column | Type | Null | Notes |
|--------|------|------|-------|
| id | BIGINT UNSIGNED | NO | PK |
| state_id | BIGINT UNSIGNED | NO | FK |
| name | VARCHAR(120) | NO | |
| centroid_point | POINT SRID 4326 | YES | |
| is_active | TINYINT(1) | NO | |

**Unique:** `(state_id, name)`. **Seed:** Tamil Nadu districts at launch; all-India import is a data task (Phase 5), schema-ready now.

#### 8.5.3 `cities` [L]

| Column | Type | Null | Notes |
|--------|------|------|-------|
| id | BIGINT UNSIGNED | NO | PK |
| district_id | BIGINT UNSIGNED | NO | FK |
| name | VARCHAR(120) | NO | |
| centroid_point | POINT SRID 4326 | NO | |
| population_band | VARCHAR(8) | YES | `>1M`, `100K-1M`, `<100K` (search weighting) |
| is_active | TINYINT(1) | NO | |

**Unique:** `(district_id, name)`. **Indexes:** SPATIAL(`centroid_point`), FULLTEXT(`name`) (autocomplete).

#### 8.5.4 `localities` [L]

| Column | Type | Null | Notes |
|--------|------|------|-------|
| id | BIGINT UNSIGNED | NO | PK |
| city_id | BIGINT UNSIGNED | NO | FK |
| name | VARCHAR(120) | NO | e.g. `Anna Nagar`, `Ariyalur town` |
| centroid_point | POINT SRID 4326 | NO | |
| geocode_source | VARCHAR(32) | YES | `census`, `post_office`, `manual` |
| is_active | TINYINT(1) | NO | |

**Unique:** `(city_id, name)`. **Indexes:** SPATIAL(`centroid_point`), FULLTEXT(`name`).
**Data strategy:** seed Chennai localities (hundreds) at launch; other cities get city-centroid fallback until localities are imported (admin "Location management" module, §18).

#### 8.5.5 `practice_areas` [L] — taxonomy

| Column | Type | Null | Notes |
|--------|------|------|-------|
| id | BIGINT UNSIGNED | NO | PK |
| code | VARCHAR(48) | NO | `family`, `criminal`, `consumer`, `labour`, `property`, `corporate`, `tax`, `ip`, `traffic` … |
| name | VARCHAR(120) | NO | |
| parent_id | BIGINT UNSIGNED | YES | self-FK (e.g., `consumer` → `consumer_protection_act` sub-area) |
| maps_to_category_id | BIGINT UNSIGNED | YES | FK→case_categories.id (matching bridge: a case in category `consumer` matches lawyers with practice area `consumer`) |
| sort_order | SMALLINT | NO | |
| is_active | TINYINT(1) | NO | |

**Unique:** `code`. Admin-managed; the `maps_to_category_id` bridge is what makes case→lawyer matching work without hardcoding.

#### 8.5.6 `lawyers` [L]

**Purpose.** The lawyer record, linked 1—1 to a `users` row (A-10). Holds the professional identity + verification + premium status.

| Column | Type | Null | Notes |
|--------|------|------|-------|
| id | BIGINT UNSIGNED | NO | PK |
| user_id | BIGINT UNSIGNED | NO | FK→users.id (unique) |
| logical_code | VARCHAR(16) | NO | `LAW-00042` |
| full_name | VARCHAR(160) | NO | |
| bar_registration_no | VARCHAR(32) | YES | unique where present |
| bar_council_code | VARCHAR(16) | YES | `TN`, `DL`, `DELHI-HC` … |
| verification_status | ENUM('none','submitted','verified','rejected','expired') | NO | default 'none' |
| verified_at | DATETIME(3) | YES | |
| verification_expires_at | DATETIME(3) | YES | periodic re-verification (e.g., annual) |
| premium_status | ENUM('none','pending_payment','active','expired','refunded','suspended') | NO | default 'none' — **the single source of truth for Premium** (§12.4) |
| premium_since | DATETIME(3) | YES | |
| premium_until | DATETIME(3) | YES | |
| is_visible | TINYINT(1) | NO | default 1 — lawyer's visibility control (§17) |
| accept_enquiries | TINYINT(1) | NO | default 1 |
| suspended_reason | VARCHAR(255) | YES | admin suspension |
| created_at | DATETIME(3) | NO | |

**PK:** `id`. **Unique:** `user_id`, `bar_registration_no` (nullable unique). **Indexes:** `(premium_status, premium_until)` (expiry sweep), `(verification_status)`, `(is_visible, premium_status)`.
**Example:**
```json
{ "logical_code": "LAW-00042", "user_id": 501, "full_name": "Adv. Karthik Subramanian",
  "bar_registration_no": "TN/1234/2015", "bar_council_code": "TN",
  "verification_status": "verified", "premium_status": "active",
  "premium_until": "2027-12-28T23:59:59Z", "is_visible": 1 }
```

#### 8.5.7 `lawyer_profiles` [L]

| Column | Type | Null | Notes |
|--------|------|------|-------|
| lawyer_id | BIGINT UNSIGNED | NO | PK, FK→lawyers.id |
| bio | TEXT | YES | |
| photo_drive_file_id | VARCHAR(64) | YES | in the lawyer's own Drive (or platform temp store for lawyers — decision: lawyer photos may be platform-stored, they are marketing assets, not client data; [PROPOSED]) |
| languages | JSON | NO | `["ta","en"]` |
| years_experience | SMALLINT | YES | |
| courts_practiced | JSON | YES | `["chennai_district","madras_hc_single_bench"]` |
| availability_note | VARCHAR(255) | YES | "Weekdays 10–6; Sundays by appointment" |
| availability_slots | JSON | YES | optional structured slots (future: booking) |
| website | VARCHAR(255) | YES | |
| profile_completeness | TINYINT | NO | 0–100, computed (feeds ranking §13.4) |
| last_updated_at | DATETIME(3) | NO | |

#### 8.5.8 `lawyer_qualifications` [L]

| Column | Type | Null | Notes |
|--------|------|------|-------|
| id | BIGINT UNSIGNED | NO | PK |
| lawyer_id | BIGINT UNSIGNED | NO | FK |
| degree | VARCHAR(120) | NO | `LL.B`, `LL.M`, `B.Com LL.B` |
| institution | VARCHAR(160) | YES | |
| year | SMALLINT | YES | |
| certificate_drive_file_id | VARCHAR(64) | YES | evidence for verification |
| verified | TINYINT(1) | NO | default 0 |

**Indexes:** `(lawyer_id, verified)`.

#### 8.5.9 `lawyer_practice_areas` [L]

| Column | Type | Null | Notes |
|--------|------|------|-------|
| lawyer_id | BIGINT UNSIGNED | NO | PK(part 1), FK |
| practice_area_id | BIGINT UNSIGNED | NO | PK(part 2), FK→practice_areas.id |
| is_primary | TINYINT(1) | NO | |
| years_in_area | SMALLINT | YES | |

**PK:** `(lawyer_id, practice_area_id)`. Max 10 areas per lawyer (app rule — keeps matching meaningful).

#### 8.5.10 `lawyer_locations` [L] — multiple practice locations

**Purpose.** A lawyer's offices. **Multiple per lawyer** (M-7.4); each pinned to the gazetteer hierarchy + exact coordinates. This is the geo-search substrate.

| Column | Type | Null | Notes |
|--------|------|------|-------|
| id | BIGINT UNSIGNED | NO | PK |
| lawyer_id | BIGINT UNSIGNED | NO | FK |
| label | VARCHAR(80) | NO | "Chennai office", "Home visits" |
| locality_id | BIGINT UNSIGNED | YES | FK→localities.id |
| city_id | BIGINT UNSIGNED | NO | FK→cities.id |
| district_id | BIGINT UNSIGNED | NO | FK→districts.id |
| state_id | BIGINT UNSIGNED | NO | FK→states.id |
| address_line | VARCHAR(255) | YES | street address (display) |
| point | POINT SRID 4326 | NO | exact office coordinates |
| is_primary | TINYINT(1) | NO | |
| serves_radius_km | DECIMAL(5,1) | YES | optional "I travel up to 20 km" |
| is_active | TINYINT(1) | NO | |

**PK:** `id`. **Indexes:** SPATIAL(`point`); `(city_id, is_active)`, `(state_id, is_active)`, `(locality_id)`.
**Example:**
```json
{ "lawyer_id": 42, "label": "Anna Nagar office", "locality_id": 2210,
  "city_id": 1101, "district_id": 9, "state_id": 63,
  "address_line": "12, 6th Ave, Anna Nagar West", "point": "POINT(13.0850 80.2000)",
  "is_primary": 1, "serves_radius_km": 15.0 }
```

#### 8.5.11 `lawyer_verification` [L] — verification workflow log

**Purpose.** Append-only record of the bar-council/KYC verification process (O-7: manual admin review at launch).

| Column | Type | Null | Notes |
|--------|------|------|-------|
| id | BIGINT UNSIGNED | NO | PK |
| lawyer_id | BIGINT UNSIGNED | NO | FK |
| check_type | ENUM('bar_registration','kyc_identity','photo_match','experience') | NO | |
| submitted_evidence | JSON | YES | `{"drive_file_id":"…","kind":"bar_certificate"}` |
| status | ENUM('pending','approved','rejected','info_requested') | NO | |
| reviewed_by | BIGINT UNSIGNED | YES | FK→users.id (admin) |
| reviewed_at | DATETIME(3) | YES | |
| reviewer_note | VARCHAR(500) | YES | |
| decided_at | DATETIME(3) | YES | |

**Indexes:** `(lawyer_id, check_type, decided_at DESC)`, `(status, submitted_at)` (queue).

#### 8.5.12 `lawyer_subscriptions` [L] — premium lifecycle

**Purpose.** The premium entitlement record. **Premium status on `lawyers` is derived from this table** (active subscription ⇔ `premium_status='active'`); the derivation is maintained transactionally by the payment/subscription services and swept by beat (expiry).

| Column | Type | Null | Notes |
|--------|------|------|-------|
| id | BIGINT UNSIGNED | NO | PK |
| lawyer_id | BIGINT UNSIGNED | NO | FK |
| plan_id | BIGINT UNSIGNED | NO | FK→pricing_plans.id |
| status | ENUM('pending_payment','active','expiring_soon','expired','refunded','cancelled') | NO | |
| started_at | DATETIME(3) | YES | |
| expires_at | DATETIME(3) | YES | |
| auto_renew | TINYINT(1) | NO | default 1 |
| refunded_at | DATETIME(3) | YES | |
| cancel_reason | VARCHAR(255) | YES | |

**Indexes:** `(lawyer_id, status)`, `(status, expires_at)` (expiry sweep: `expiring_soon` at T-7d, `expired` at T-0).
**Status-change rules (§12.4):**
- payment verified → `active` (transactional with `payments` row);
- expiry (no renewal) → `expired`; `lawyers.premium_status` flips to `expired` — the lawyer **remains listed in the Recommended section** (they are still a registered lawyer), just loses the Premium section;
- refund → `refunded`; Premium listing removed **immediately** (webhook-triggered, not waiting for sweep);
- suspension (admin, e.g., conduct) → `suspended`; removed from both sections.

#### 8.5.13 `lawyer_payments` [L]

**Purpose.** Lawyer-side payment records (registration/premium fees). Mirrors the generic `payments` table semantics but scoped for lawyer billing reporting.

| Column | Type | Null | Notes |
|--------|------|------|-------|
| id | BIGINT UNSIGNED | NO | PK |
| lawyer_id | BIGINT UNSIGNED | NO | FK |
| subscription_id | BIGINT UNSIGNED | YES | FK |
| payment_id | BIGINT UNSIGNED | NO | FK→payments.id (the generic record) |
| amount | DECIMAL(10,2) | NO | |
| currency | CHAR(3) | NO | |
| purpose | ENUM('premium_registration','premium_renewal','refund') | NO | |
| paid_at | DATETIME(3) | NO | |

**Indexes:** `(lawyer_id, paid_at DESC)`, `(purpose, paid_at)`.

#### 8.5.14 `lawyer_recommendations` [L] — recommendation event log

**Purpose.** **Not** a cache of results (results are computed per query, §13.4) — an **event log** of what was shown to whom: the analytics/A-B substrate and the audit trail for "why was this lawyer shown".

| Column | Type | Null | Notes |
|--------|------|------|-------|
| id | BIGINT UNSIGNED | NO | PK |
| requester_user_id | BIGINT UNSIGNED | NO | FK (citizen) |
| case_id | BIGINT UNSIGNED | YES | the case that drove the search |
| query_params | JSON | NO | `{"locality_id":2210,"radius_km":10,"practice_area":"consumer"}` |
| engine_version | VARCHAR(16) | NO | ranking algorithm version |
| section | ENUM('premium','recommended') | NO | |
| lawyer_id | BIGINT UNSIGNED | NO | FK |
| rank | SMALLINT | NO | position shown |
| score_breakdown | JSON | NO | `{"geo":0.42,"specialization":0.3,"verification":0.15,"completeness":0.1,"availability":0.03}` |
| total_score | DECIMAL(6,4) | NO | |
| shown_at | DATETIME(3) | NO | |
| contacted | TINYINT(1) | NO | default 0 — flipped when the user initiates contact (conversion metric) |

**Indexes:** `(requester_user_id, shown_at DESC)`, `(lawyer_id, shown_at DESC)`, `(shown_at)` (monthly partition candidate).

#### 8.5.15 `lawyer_enquiries` [L] — client→lawyer contact

**Purpose.** The contact-exchange record (the O-5 default: contact-only). A citizen "connects" with a lawyer; the lawyer sees the enquiry (case summary excerpt + contact) and can respond. Full case access is a later feature.

| Column | Type | Null | Notes |
|--------|------|------|-------|
| id | BIGINT UNSIGNED | NO | PK |
| case_id | BIGINT UNSIGNED | YES | FK |
| citizen_user_id | BIGINT UNSIGNED | NO | FK |
| lawyer_id | BIGINT UNSIGNED | NO | FK |
| message | TEXT | YES | the citizen's note |
| status | ENUM('sent','seen','responded','declined','closed') | NO | default 'sent' |
| consent_ref | BIGINT UNSIGNED | NO | FK→user_consents.id (the `lawyer_contact` consent that authorized sharing) |
| responded_at | DATETIME(3) | YES | |
| closed_at | DATETIME(3) | YES | |
| created_at | DATETIME(3) | NO | |

**Indexes:** `(lawyer_id, status, created_at DESC)` (lawyer inbox), `(citizen_user_id, created_at DESC)`.

### 8.6 Courts domain

Design context: §11 (full model). The key structural rule (M-10): **court level and bench type are separate entities** — a Division Bench is a configuration of a High Court, not a court level of its own.

#### 8.6.1 `court_levels` [L]

| Column | Type | Null | Notes |
|--------|------|------|-------|
| id | SMALLINT UNSIGNED | NO | PK |
| code | VARCHAR(32) | NO | `magistrate`, `sessions`, `high_court`, `supreme_court` — unique |
| name | VARCHAR(120) | NO | |
| ordinal | SMALLINT | NO | 1 mag → 2 sessions → 3 HC → 4 SC (appeal-path ordering) |
| judiciary_branch | ENUM('subordinate','high_court','supreme') | NO | **magistrate + sessions = `subordinate`** (M-10) |
| description | TEXT | YES | |
| is_active | TINYINT(1) | NO | |

**Seed:** the four levels exactly as mandated. Admin may add levels (e.g., `tribunal`, `niyoga_...`) for completeness; the four are the launch set.

#### 8.6.2 `court_bench_types` [L]

| Column | Type | Null | Notes |
|--------|------|------|-------|
| id | SMALLINT UNSIGNED | NO | PK |
| code | VARCHAR(32) | NO | `single_bench`, `division_bench`, `larger_bench` — unique |
| name | VARCHAR(120) | NO | |
| min_judges | TINYINT | NO | 1 / 2 / 3+ |
| applies_to_level_id | SMALLINT UNSIGNED | YES | FK→court_levels.id — NULL = applicable to any level that uses benches; in practice set for `high_court` and `supreme_court` |
| description | TEXT | YES | |
| is_active | TINYINT(1) | NO | |

**Seed:** Single Bench (min 1), Division Bench (min 2, applies_to high_court + supreme_court), Larger Bench (min 3, applies_to high_court + supreme_court).
**Note:** subordinate courts are effectively single-judge at launch; the model allows (but does not seed) bench annotations there, so the schema stays honest about the distinction.

#### 8.6.3 `courts` [L]

**Purpose.** A registered court: a real institution at a real place with a level. This is where "all Indian High Courts" and the Supreme Court live.

| Column | Type | Null | Notes |
|--------|------|------|-------|
| id | BIGINT UNSIGNED | NO | PK |
| name | VARCHAR(200) | NO | "Madras High Court", "Chennai District Court", "Supreme Court of India" |
| level_id | SMALLINT UNSIGNED | NO | FK→court_levels.id |
| state_id | BIGINT UNSIGNED | YES | FK→states.id — NULL for the Supreme Court (pan-India) |
| district_id | BIGINT UNSIGNED | YES | FK — NULL for HC/SC |
| parent_court_id | BIGINT UNSIGNED | YES | self-FK — appeal path (district → sessions → HC → SC); NULL at the top |
| seat_name | VARCHAR(120) | YES | for multi-seat High Courts: "Madras", "Puducherry" (a HC with 2 seats = 2 `courts` rows sharing `hc_group_code`) |
| hc_group_code | VARCHAR(16) | YES | groups the seat rows of one High Court ("MHCT" = Madras HC) |
| jurisdiction_note | VARCHAR(500) | YES | "covers TN + Puducherry" |
| established_year | SMALLINT | YES | |
| is_active | TINYINT(1) | NO | |

**Unique:** `(name, state_id, seat_name)`. **Indexes:** `(level_id, state_id, is_active)`, `(district_id)`, `(parent_court_id)`.
**Seed strategy:** Supreme Court (1 row) + all 25 High Courts (28 rows counting multi-seat) at launch; district/sessions/magistrate courts imported per state as needed (Tamil Nadu first — a data task, not a code task).
**Example:**
```json
{ "name": "Madras High Court", "level_id": 3, "state_id": 63, "hc_group_code": "MHCT",
  "seat_name": "Madras", "jurisdiction_note": "Tamil Nadu and Puducherry" }
```

#### 8.6.4 `court_locations` [L]

**Purpose.** Physical hearing locations of a court (a High Court may sit at multiple buildings; a district court may have annexes). Separated from `courts` so one court can have many locations, and so geo queries ("courts near me") work at building precision.

| Column | Type | Null | Notes |
|--------|------|------|-------|
| id | BIGINT UNSIGNED | NO | PK |
| court_id | BIGINT UNSIGNED | NO | FK |
| label | VARCHAR(120) | NO | "Main building", "Annexure II" |
| address_line | VARCHAR(255) | YES | |
| locality_id | BIGINT UNSIGNED | YES | FK→localities.id |
| city_id | BIGINT UNSIGNED | YES | FK |
| point | POINT SRID 4326 | YES | |
| is_primary | TINYINT(1) | NO | |
| is_active | TINYINT(1) | NO | |

**Indexes:** `(court_id, is_primary)`, SPATIAL(`point`) [O].

#### 8.6.5 `case_court_assignments` [L]

**Purpose.** A case's relationship to courts over time: where it was filed, where hearings occur, which bench (if HC/SC), and hearing schedule. A case may have multiple assignments (appeal moves it up the hierarchy; a transfer moves it sideways).

| Column | Type | Null | Notes |
|--------|------|------|-------|
| id | BIGINT UNSIGNED | NO | PK |
| case_id | BIGINT UNSIGNED | NO | FK |
| court_id | BIGINT UNSIGNED | NO | FK |
| bench_type_id | SMALLINT UNSIGNED | YES | FK→court_bench_types.id — **NULL for subordinate courts** (single judge); set for HC/SC matters |
| case_number_local | VARCHAR(64) | YES | the court's own case number ("OS No. 1234/2026") |
| role | ENUM('originating','appellate','transfer_in','transfer_out') | NO | default 'originating' |
| status | ENUM('filed','hearing','adjourned','disposed','withdrawn') | NO | default 'filed' |
| next_hearing_on | DATE | YES | |
| next_hearing_note | VARCHAR(255) | YES | "Bench: Division (Justices X, Y)" |
| disposed_on | DATE | YES | |
| outcome_note | VARCHAR(500) | YES | |
| assigned_by | ENUM('user','lawyer','admin','ai_suggested') | NO | |
| created_at | DATETIME(3) | NO | |

**Indexes:** `(case_id, status)`, `(court_id, next_hearing_on)` (court-side views, later), `(bench_type_id, court_id)` [O].
**Example:**
```json
{ "case_id": 123, "court_id": 3107, "bench_type_id": null,
  "case_number_local": "OS No. 1234/2026", "role": "originating",
  "status": "hearing", "next_hearing_on": "2027-01-15" }
```

### 8.7 Commercial domain

#### 8.7.1 `pricing_plans` [L]

**Purpose.** All sellable plans in one table: citizen report tiers (B-4) and lawyer premium plans (O-3). Admin-managed; historical prices preserved via `effective_from`.

| Column | Type | Null | Notes |
|--------|------|------|-------|
| id | BIGINT UNSIGNED | NO | PK |
| code | VARCHAR(32) | NO | `report_free`, `report_s`, `report_m`, `report_l`, `report_xl`, `senior_review`, `lawyer_premium_annual` … |
| kind | ENUM('citizen_report','citizen_service','lawyer_subscription') | NO | |
| name | VARCHAR(120) | NO | |
| price | DECIMAL(10,2) | NO | |
| currency | CHAR(3) | NO | `INR`, `EUR` |
| size_min_kb | INT | YES | report tiers only |
| size_max_kb | INT | YES | |
| duration_days | INT | YES | lawyer plans only |
| effective_from | DATETIME(3) | NO | |
| is_active | TINYINT(1) | NO | |

**Unique:** `(code, effective_from)`. **Seed:** the five report tiers + senior review (B-4) + one placeholder premium plan (amount pending O-3).

#### 8.7.2 `subscriptions` [L] — citizen subscriptions

**Purpose.** Citizen entitlements (currently: report-tier unlocks; future: a "junior+" monthly tier if the business adds one). Lawyer premium subscriptions live in `lawyer_subscriptions` (scoped, §8.5.12) — both derive from `pricing_plans`.

| Column | Type | Null | Notes |
|--------|------|------|-------|
| id | BIGINT UNSIGNED | NO | PK |
| user_id | BIGINT UNSIGNED | NO | FK |
| plan_id | BIGINT UNSIGNED | NO | FK |
| status | ENUM('pending_payment','active','expired','refunded','cancelled') | NO | |
| started_at | DATETIME(3) | YES | |
| expires_at | DATETIME(3) | YES | |
| auto_renew | TINYINT(1) | NO | default 0 (citizen: one-shot tiers) |

**Indexes:** `(user_id, status)`, `(status, expires_at)`.

#### 8.7.3 `payments` [L] — the money table

**Purpose.** Every payment event (citizen or lawyer), the authoritative record that reconciles with the gateway. **Transaction invariants:** a payment row + its entitlement effect (subscription activation / report unlock / premium activation) commit atomically; webhook re-delivery is absorbed by `provider_event_id` uniqueness.

| Column | Type | Null | Notes |
|--------|------|------|-------|
| id | BIGINT UNSIGNED | NO | PK |
| logical_code | VARCHAR(20) | NO | `PAY-2026-0000123` |
| payer_user_id | BIGINT UNSIGNED | NO | FK (citizen or lawyer user) |
| payer_segment | ENUM('citizen','firm','lawyer') | NO | |
| plan_id | BIGINT UNSIGNED | YES | FK (NULL for ad-hoc) |
| reference_kind | ENUM('report','subscription','lawyer_premium','service','other') | NO | |
| reference_id | BIGINT UNSIGNED | YES | reports.id / subscriptions.id / lawyer_subscriptions.id |
| amount | DECIMAL(10,2) | NO | |
| currency | CHAR(3) | NO | |
| gateway | VARCHAR(16) | NO | `razorpay` |
| gateway_order_id | VARCHAR(64) | YES | unique |
| gateway_payment_id | VARCHAR(64) | YES | unique |
| gateway_event_id | VARCHAR(64) | YES | unique — webhook idempotency key |
| method | ENUM('upi','card','netbanking','wallet','cheque','cash') | YES | |
| status | ENUM('initiated','authorized','captured','failed','refunded','partially_refunded') | NO | |
| initiated_at | DATETIME(3) | NO | |
| captured_at | DATETIME(3) | YES | |
| refunded_at | DATETIME(3) | YES | |
| refund_amount | DECIMAL(10,2) | YES | |
| failure_reason | VARCHAR(255) | YES | sanitized |
| invoice_id | BIGINT UNSIGNED | YES | FK→invoices.id |

**PK:** `id`. **Unique:** `logical_code`, `gateway_order_id`, `gateway_payment_id`, `gateway_event_id`. **Indexes:** `(payer_user_id, captured_at DESC)`, `(status, captured_at)`, `(reference_kind, reference_id)`.
**Example:**
```json
{ "logical_code": "PAY-2026-0000123", "payer_user_id": 42, "payer_segment": "citizen",
  "plan_id": 6, "reference_kind": "report", "reference_id": 12,
  "amount": 1999.00, "currency": "INR", "gateway": "razorpay",
  "gateway_order_id": "order_Nx8…", "method": "upi", "status": "captured",
  "captured_at": "2026-12-30T14:22:10Z" }
```

#### 8.7.4 `invoices` [L]

| Column | Type | Null | Notes |
|--------|------|------|-------|
| id | BIGINT UNSIGNED | NO | PK |
| invoice_no | VARCHAR(24) | NO | unique, sequential per year (`INV-2026-000123`) |
| user_id | BIGINT UNSIGNED | NO | FK |
| segment | ENUM('citizen','lawyer','firm') | NO | |
| line_items | JSON | NO | `[{plan_code, qty, unit_price, amount}]` |
| total | DECIMAL(12,2) | NO | |
| currency | CHAR(3) | NO | |
| status | ENUM('draft','issued','paid','void') | NO | |
| issued_at | DATETIME(3) | YES | |
| paid_at | DATETIME(3) | YES | |

**Indexes:** `(user_id, issued_at DESC)`, `(status, issued_at)`.

#### 8.7.5 `usage_ledger` [L]

**Purpose.** Per-user consumption ledger (AI calls, storage-equivalents, report renders) — the fairness/billing substrate and the "you have used X of your free tier" meter.

| Column | Type | Null | Notes |
|--------|------|------|-------|
| id | BIGINT UNSIGNED | NO | PK |
| user_id | BIGINT UNSIGNED | NO | FK |
| segment | ENUM('citizen','firm') | NO | |
| metric | VARCHAR(32) | NO | `ai_call`, `ocr_page`, `report_render`, `storage_mb_month` … |
| quantity | DECIMAL(12,3) | NO | |
| cost_units | DECIMAL(10,4) | NO | |
| case_id | BIGINT UNSIGNED | YES | FK |
| occurred_at | DATETIME(3) | NO | |

**Indexes:** `(user_id, metric, occurred_at)`, `(occurred_at)` (monthly partition candidate).

#### 8.7.6 `refunds` [L]

**Purpose.** Refund events (full or partial, citizen or lawyer), reconciled with the gateway. A `payments` row may have several partial refunds; `payments.refund_amount`/`refunded_at` are denormalized totals kept in sync by the refund transaction.

| Column | Type | Null | Notes |
|--------|------|------|-------|
| id | BIGINT UNSIGNED | NO | PK |
| logical_code | VARCHAR(24) | NO | `RFD-2026-0000012` — unique |
| payment_id | BIGINT UNSIGNED | NO | FK→payments.id |
| amount | DECIMAL(10,2) | NO | |
| currency | CHAR(3) | NO | |
| gateway_ref | VARCHAR(64) | YES | gateway refund id — unique (idempotency) |
| status | ENUM('requested','processing','completed','failed') | NO | default `requested` |
| reason | VARCHAR(255) | NO | e.g. `service_not_delivered`, `duplicate_charge`, `lawyer_premium_cancellation` |
| requested_by | BIGINT UNSIGNED | NO | FK→users.id (admin) |
| requested_at | DATETIME(3) | NO | |
| completed_at | DATETIME(3) | YES | |
| audit_ref | BIGINT UNSIGNED | YES | FK→audit_logs.id |

**Unique:** `logical_code`, `gateway_ref`. **Indexes:** `(payment_id, status)`, `(status, requested_at)`.
**Invariant:** `SUM(refunds.amount WHERE completed) ≤ payments.amount` — enforced in the refund TXN.

### 8.8 Administration & operations domain

#### 8.8.1 `audit_logs` [L] — append-only

**Purpose.** The platform's accountability spine. Every privileged or sensitive action writes here: admin actions, consent changes, payment state changes, verification decisions, deletions, Drive disconnects, export grants. **Append-only: no UPDATE/DELETE privileges for the app user on this table** (enforced at the MySQL user level, §7.11).

| Column | Type | Null | Notes |
|--------|------|------|-------|
| id | BIGINT UNSIGNED | NO | PK |
| actor_type | ENUM('user','admin','system','webhook','worker') | NO | |
| actor_id | BIGINT UNSIGNED | YES | users.id where applicable |
| actor_ip_hash | CHAR(64) | YES | |
| action | VARCHAR(64) | NO | `admin.lawyer.suspend`, `consent.withdraw`, `payment.refund`, `deletion.request` … |
| target_kind | VARCHAR(32) | YES | `user`, `case`, `lawyer`, `payment` … |
| target_id | BIGINT UNSIGNED | YES | |
| case_id | BIGINT UNSIGNED | YES | FK (denormalized for case-scoped audit views) |
| before_state | JSON | YES | sanitized snapshot |
| after_state | JSON | YES | |
| reason | VARCHAR(500) | YES | |
| occurred_at | DATETIME(3) | NO | |

**Indexes:** `(actor_id, occurred_at DESC)`, `(target_kind, target_id, occurred_at DESC)`, `(action, occurred_at)`, `(case_id, occurred_at DESC)`.
**Retention:** 7 years hot (legal-hold friendly), then archived to cold storage (§22.7). Partition by month from day one [PROPOSED].

#### 8.8.2 `system_settings` [L]

**Purpose.** Runtime configuration that admins can change without deploys: feature flags, current terms version, rate-limit knobs, maintenance banner, recommendation weights (versioned!), model profile mapping.

| Column | Type | Null | Notes |
|--------|------|------|-------|
| key | VARCHAR(64) | NO | PK |
| value | JSON | NO | |
| description | VARCHAR(255) | YES | |
| changed_by | BIGINT UNSIGNED | YES | FK→users.id |
| changed_at | DATETIME(3) | NO | |

**Seed keys:** `terms_current_version` (`"2026.12.29-1"`), `feature.lawyer_directory` (bool), `recommendation.weights_v1` (JSON — the ranking weights, versioned so `lawyer_recommendations.engine_version` is meaningful), `model.citizen_default` (profile name), `maintenance.banner` (null | text).

#### 8.8.3 `notifications` [L]

**Purpose.** In-app notification feed (email/SMS are side-effects, tracked in `notification_deliveries` [O]).

| Column | Type | Null | Notes |
|--------|------|------|-------|
| id | BIGINT UNSIGNED | NO | PK |
| user_id | BIGINT UNSIGNED | NO | FK |
| kind | VARCHAR(32) | NO | `report_ready`, `payment_captured`, `lawyer_enquiry`, `hearing_reminder`, `consent_expired`, `premium_expiring` … |
| title | VARCHAR(200) | NO | |
| body | VARCHAR(500) | NO | |
| link_ref | VARCHAR(128) | YES | deep-link target (`case:91-TN-CIV-261230-0001-RENT-REFUND`) |
| read_at | DATETIME(3) | YES | |
| created_at | DATETIME(3) | NO | |

**Indexes:** `(user_id, read_at, created_at DESC)`. Delivery: beat sweeps `deadlines.next_hearing_on` (T-2d, T-1d, T-0) and `*_subscriptions.expires_at` (T-7d) to generate reminders.

#### 8.8.4 `support_tickets` [L]

| Column | Type | Null | Notes |
|--------|------|------|-------|
| id | BIGINT UNSIGNED | NO | PK |
| ticket_no | VARCHAR(16) | NO | unique `SUP-2026-00042` |
| user_id | BIGINT UNSIGNED | NO | FK |
| subject | VARCHAR(200) | NO | |
| body | TEXT | NO | |
| case_id | BIGINT UNSIGNED | YES | FK |
| priority | ENUM('low','normal','high','urgent') | NO | |
| status | ENUM('open','in_progress','waiting_user','resolved','closed') | NO | |
| assignee_id | BIGINT UNSIGNED | YES | FK→users.id (admin/support) |
| resolved_at | DATETIME(3) | YES | |
| created_at | DATETIME(3) | NO | |

**Indexes:** `(status, priority, created_at)`, `(assignee_id, status)`.

#### 8.8.5 `analytics_snapshots` [E]

**Purpose.** Scheduled materializations for the admin dashboards (daily/weekly aggregates: registrations, case creation by category, premium conversions, enquiry volumes, AI cost) — keeps analytics off the primary read path (§7.10).

| Column | Type | Null | Notes |
|--------|------|------|-------|
| id | BIGINT UNSIGNED | NO | PK |
| period | DATE | NO | snapshot date |
| metric | VARCHAR(48) | NO | `cases_created`, `premium_activations`, `ai_cost_units` … |
| dimension | VARCHAR(48) | YES | `category:consumer`, `state:IN-TN` … |
| value | DECIMAL(16,3) | NO | |

**Unique:** `(period, metric, dimension)`.

### 8.9 Entity-relationship diagram (Mermaid)

```mermaid
erDiagram
    users ||--|| user_profiles : has
    users ||--o{ user_sessions : "opens"
    users ||--o{ user_roles : "holds"
    users ||--o{ user_consents : "gives"
    users ||--o{ deletion_requests : "files"
    users ||--o{ drive_connections : "connects"
    users ||--o{ subscriptions : "buys"
    users ||--o{ payments : "makes"
    users ||--o{ notifications : "receives"
    users ||--o{ support_tickets : "raises"
    users ||--o{ auth_identities : "authenticates via"
    users ||--o| lawyers : "is (role=lawyer)"

    lawyers ||--|| lawyer_profiles : has
    lawyers ||--o{ lawyer_qualifications : "holds"
    lawyers ||--o{ lawyer_practice_areas : "practices"
    lawyers ||--o{ lawyer_locations : "sits at"
    lawyers ||--o{ lawyer_verification : "undergoes"
    lawyers ||--o{ lawyer_subscriptions : "holds"
    lawyers ||--o{ lawyer_payments : "makes"
    lawyers ||--o{ lawyer_enquiries : "receives"
    lawyers ||--o{ lawyer_recommendations : "appears in"

    practice_areas }o--|| case_categories : "maps to"
    localities }o--|| cities : "in"
    cities }o--|| districts : "in"
    districts }o--|| states : "in"
    lawyer_locations }o--|| localities : "pinned to"
    lawyer_locations }o--|| cities : "pinned to"

    case_divisions ||--o{ case_category_divisions : "contains"
    case_categories ||--o{ case_category_divisions : "belongs to"
    case_categories ||--o{ case_subcategories : "has"
    case_categories ||--o{ case_categories : "parent of (subcats)"
    case_categories ||--o{ playbooks : "drives"
    playbooks ||--o{ playbook_steps : "sequences"

    court_levels ||--o{ courts : "classifies"
    court_levels ||--o{ court_bench_types : "applies to"
    states ||--o{ courts : "hosts"
    courts ||--o{ court_locations : "sits at"
    courts ||--o{ case_court_assignments : "hears"
    courts ||--o| courts : "parent (appeal path)"

    users ||--o{ cases : "owns"
    case_divisions ||--o{ cases : "divides"
    case_categories ||--o{ cases : "classifies"
    case_subcategories ||--o{ cases : "refines"
    case_statuses ||--o{ cases : "tracks"
    case_number_sequences ||--o{ cases : "numbers"
    courts ||--o{ case_court_assignments : ""
    case_bench_types : "bench_type_id (nullable)"
    cases ||--o{ case_participants : "involves"
    cases ||--o{ case_events : "logs"
    cases ||--o{ case_status_history : "transitions"
    cases ||--o{ case_pending_actions : "owes"
    cases ||--o{ case_timelines : "narrates"
    cases ||--|| case_playbook_state : "progresses via"
    cases ||--o{ missing_doc_register : "tracks"
    cases ||--o{ facts : "asserts"
    cases ||--o{ fact_conflicts : "surfaces"
    cases ||--o{ ai_summaries : "summarizes"
    cases ||--o{ conversation_sessions : "discusses in"
    cases ||--o{ deadlines : "bound by"
    cases ||--o| reports : "produces"
    reports ||--o{ report_versions : "renders"

    drive_connections ||--o{ drive_folders : "roots"
    drive_folders ||--o{ drive_folders : "parent of"
    drive_folders ||--o{ drive_documents : "contains"
    cases ||--o{ drive_documents : "stores refs to"
    drive_documents ||--o{ document_versions : "versions"
    drive_documents ||--o{ document_chunks : "extracts"
    drive_documents ||--o{ extraction_runs : "records"
    drive_documents ||--o{ extracted_metadata : "yields"
    drive_documents ||--|| document_analysis : "assessed by"
    drive_documents ||--o{ processing_history : "audited by"
    drive_documents ||--o{ drive_permissions : "guarded by"
    drive_connections ||--o{ drive_sync_logs : "syncs"

    conversation_sessions ||--o{ conversation_messages : "contains"
    facts ||--o{ fact_corrections : "corrected by"
    ai_tasks ||--o{ ai_jobs : "defines"
    ai_jobs ||--o{ ai_calls : "spends"
    pricing_plans ||--o{ subscriptions : "priced as"
    pricing_plans ||--o{ lawyer_subscriptions : "priced as"
    payments ||--o| invoices : "settles"
    payments ||--o{ refunds : "refunded via"
```

*(Mermaid note: `case_bench_types` appears as a textual annotation because the relationship is `case_court_assignments.bench_type_id → court_bench_types.id`; drawn implicitly.)*

### 8.10 Release-tier matrix

| Tier | Tables |
|------|--------|
| **[L] Launch (Phases 1–7)** | users, user_profiles, user_roles, user_sessions, user_consents, email_verifications, deletion_requests · case_divisions, case_categories, case_category_divisions, case_subcategories, case_statuses, cases, case_participants, case_events, case_timelines, case_playbook_state, missing_doc_register, case_number_sequences, case_status_history · drive_connections, drive_folders, drive_documents, document_versions, drive_permissions, drive_sync_logs · ai_jobs, ai_tasks, ai_calls, document_chunks, extraction_runs, extracted_metadata, document_analysis, facts, fact_conflicts, fact_corrections, ai_summaries, conversation_sessions, conversation_messages, processing_history, reports, report_versions, deadlines, deadline_rules, legal_refs, playbooks, playbook_steps, case_pending_actions · states, districts, cities, localities, practice_areas, lawyers, lawyer_profiles, lawyer_qualifications, lawyer_practice_areas, lawyer_locations, lawyer_verification, lawyer_subscriptions, lawyer_payments, lawyer_recommendations, lawyer_enquiries · court_levels, court_bench_types, courts, court_locations, case_court_assignments · pricing_plans, subscriptions, payments, invoices, usage_ledger, refunds · audit_logs, system_settings, notifications, support_tickets |
| **[E] Later expansion** | auth_identities; analytics_snapshots; FULLTEXT on conversation_messages; court_locations SPATIAL index; monthly partitions on audit_logs/ai_calls/lawyer_recommendations/usage_ledger |
| **[F] Future firm (§24)** | firms, firm_members, firm_roles, matters, firm_clients, firm_storage_adapters, firm_ai_configs, firm_billing, matter_permissions (new tables, new segment values — **no citizen table changes**) |
| **[O] Optional** | Redis Stack vector leg (embedding_ref populated); lawyer availability_slots booking; drive_push_watch (Pub/Sub) instead of poll-sync; SMS/WhatsApp delivery rows |

**Total: ~62 tables at launch.** Every launch table is justified by a named screen, API, or invariant above; no speculative tables.

---

## 9. Google Drive Zero-Storage Architecture

This is the platform's defining constraint (M-4) and its strongest privacy story. **Originals never leave the client's Drive except as transient bytes in a worker's tmpfs during authorized processing.** MySQL stores references, metadata, and derived data only.

### 9.1 OAuth authorization flow [PROPOSED]

Standard **OAuth 2.0 authorization-code flow** (confidential web client), with PKCE added as defense-in-depth. The user is redirected to Google; the app never sees the password.

```mermaid
sequenceDiagram
    autonumber
    participant U as Citizen browser
    participant API as API service
    participant DB as MySQL
    participant G as Google OAuth
    participant DRV as Google Drive API

    U->>API: POST /api/v1/drive/connect {scope_level}
    API->>DB: create drive_connections row (status=pending, scope_level)
    API-->>U: 302 → accounts.google.com/o/oauth2/v2/auth<br/>(client_id, redirect_uri, scope, state=CSRF, code_challenge)
    U->>G: user reviews scopes, clicks "Allow"
    G-->>U: redirect_uri?code=…&state=…
    U->>API: GET /api/v1/drive/callback?code&state
    API->>API: verify state (CSRF), exchange code + code_verifier<br/>for tokens (server-side, over TLS)
    API->>API: encrypt refresh_token (AES-256-GCM, §9.5)
    API->>DB: update drive_connections (tokens, status=active)
    API->>DRV: GET /about (validate token, get account email/name)
    API->>DRV: create LegalLib root folder (idempotent, §9.4)
    API->>DB: store root_folder_id
    API-->>U: "Drive connected" (redirect to app)
```

**Security properties:**
- `state` is a per-flow CSRF token (single-use, 10-min TTL, Redis).
- `redirect_uri` is an exact-match allowlist (Google enforces; we re-verify).
- Token exchange happens **server-side only**; the client never holds the `client_secret` or the tokens.
- The access token is kept **only in a short-lived in-memory/Redis cache** (TTL = its lifetime, ≤1 h); **only the refresh token is persisted** (encrypted, §9.5). A stolen database row is useless without the envelope key, which lives in the secrets manager, not the DB.

### 9.2 Minimum required permissions (scopes)

| Scope level | Google scope | What it permits | When used |
|-------------|--------------|-----------------|-----------|
| **Default: app-scoped** | `https://www.googleapis.com/auth/drive.file` | Read/write **only files and folders the app created or the user explicitly shared with the app** | All normal operation. The app creates the LegalLib tree; everything it manages lives inside it. |
| **Optional: import** | `https://www.googleapis.com/auth/drive.readonly` | Read-only access to **any** file the user chooses to import (e.g., an existing PDF outside LegalLib) | Offered at connect time as an opt-in ("Import documents from elsewhere in your Drive?"). Imported files are **referenced, not moved** — the user keeps full ownership; the app never writes to foreign files. |
| Never requested | `https://www.googleapis.com/auth/drive` (full) | Everything | **Explicitly rejected** — violates data minimization (DPDP §22.4). |

**Rationale:** `drive.file` is the narrowest scope that supports the full product (create folders, upload, download, rename, trash *within the app's own tree*). The readonly-import scope is additive and opt-in. Both are revocable by the user at any time in Google's account settings.

### 9.3 Folder creation & access management

- On connect, the worker creates the **LegalLib root folder** (name `LegalLib` or `NYAYALIB`/`LEGALLIB` by locale) via `folders.create` (metadata-only, no body) — idempotent: if a root already exists for this connection (detected via `drive_folders.root`), it is reused.
- Folder creation is **asynchronous** (job `drive.bootstrap_tree`): case folders are created lazily at case creation; the `drive_folders.status='pending'` row exists from the MySQL commit, so the invariant holds even if Drive is briefly unreachable.
- **Access management:** the app's service account is **not** added as a collaborator (with `drive.file` scope the app acts *as the user* — no extra grants needed). `drive_permissions` rows record the *logical* access model (owner user + app service) and are the enforcement point for any future sharing (lawyer view, §8.3.5).
- The user can rename/move/delete LegalLib folders freely; the DB tracks by **Drive ID**, so renames are harmless. Deletions are detected by the sync sweep (§9.8) and surfaced ("your case folder was deleted — reconnect or recreate").

### 9.4 Folder hierarchy (numbered, ID-anchored)

**Proposed default tree** (the Master Request's example, adopted as the default template; numbering is a *template*, stored in `system_settings.drive_folder_template` so admins can renumber without code changes):

```
LegalLib/                              ← root (drive_folders.slot_code = root)
├── 10_Cases/                          ← slot: 10_cases
│   ├── 91-TN-CIV-261230-0001-RENT-REFUND/  ← slot: 10_cases.<case_number> (case root; named by case number, NOT by title — §32)
│   │   ├── 10_Original_Documents/     ← user-uploaded originals
│   │   ├── 20_Conversations/          ← exported chat threads (PDF/JSON exports)
│   │   ├── 30_Images/                 ← photos, scans (originals)
│   │   ├── 40_Videos/                 ← video evidence (originals)
│   │   ├── 50_Legal_Reports/          ← lawyer/external legal documents
│   │   ├── 60_AI_Summaries/           ← generated summary exports (derived)
│   │   ├── 70_Court_Documents/        ← filings, orders, notices
│   │   └── 80_Final_Reports/          ← final case-file report exports
│   └── 91-TN-CRI-261230-0002-FIR-MATTER/ …
├── 20_Profile_Documents/              ← ID proofs, address proof (case-independent)
├── 30_Additional_Evidence/            ← evidence not tied to one case yet
└── 40_Exports/                        ← bulk exports, term snapshots, data-portability dumps
```

**Rules:**
1. **Identity is the Drive ID.** `drive_folders.drive_id` / `drive_documents.drive_file_id` are the stable keys; `name` and `path` are display-only. Renaming, moving within LegalLib, or Google's own ID stability all preserve referential integrity.
2. **Case folders are named by the standardized case number** (`91-TN-CIV-261230-0001-RENT-REFUND`, §32), never by the case title — display titles change; case numbers are immutable. The maximum case-number length is 62 characters, comfortably inside Drive's 255-character name limit.
3. **Slot codes are the structural truth** (`slot_code` column): the app locates "the originals folder of case X" by `(case_id, slot_code='10_cases.<case_number>')`, not by walking names.
4. Numbering (10/20/30…) is cosmetic ordering; the template is data, not code — admins can add slots (e.g., `90_Archive`) via settings.
5. Uploads land in the slot matching the document's media kind (originals → `10_Original_Documents`; photos → `30_Images`; etc.); the API decides the slot, the user can drag-move files in Drive afterwards (sync detects the move, updates `folder_id`).

### 9.5 Token storage & encryption

- **Envelope encryption:** a master key (KEK) lives in the deployment secrets (env/secret-manager), never in the repo or DB. Each `drive_connections` row gets a random **DEK** (256-bit) at connect time; the refresh token is encrypted with the DEK via **AES-256-GCM**; the DEK is wrapped by the KEK. Stored: `refresh_token_enc` (ciphertext), `token_nonce` (GCM nonce), `token_key_version`.
- **Key rotation:** `token_key_version` supports re-wrapping DEKs under a new KEK via a beat job (rotate KEK → re-wrap all rows in batches → verify). Rotation target: annual or on personnel change.
- **Access:** only the API/worker processes decrypt (they hold the KEK). DB dumps, backups, and admin screens never display tokens; the admin UI shows masked state only.
- **Destruction:** on disconnect, revocation, or account deletion, the ciphertext rows are overwritten/deleted and the DEK discarded (cryptographic erasure — §22.7).

### 9.6 Expired-token handling & revocation

| Situation | Detection | Handling |
|-----------|-----------|----------|
| Access token expired (normal, hourly) | `access_expires_at` check before each call | Silent refresh via refresh token; update `last_refresh_at`; cache new access token in Redis (TTL-bounded) |
| Refresh fails transiently (network) | exception | Retry with backoff (3×); connection stays `active`; jobs re-queue |
| Refresh fails with `invalid_grant` | Google error | User revoked access or token invalidated → `status='revoked'`; UI prompts reconnect; **no data is deleted** (metadata remains; the user can reconnect to restore access) |
| User revokes in Google account settings | next API call / scheduled sweep (daily, `last_valid_at` probe) | Same as above; `disconnect_reason='user_revoked'`; audit log row |
| User deletes the LegalLib folder | sync sweep finds root missing | `status='disconnected'` + notification; reconnect flow recreates the tree; documents marked `unavailable` until restored |
| Google account deleted | API 404 on about | `status='revoked'`; case documents become permanently unavailable (metadata retained, flagged); user informed; deletion request honored per §22.7 |

**Re-auth UX:** a persistent banner ("Drive access expired — reconnect") on any screen that needs Drive; reconnect is a single click (same OAuth flow, §9.1), and the sync sweep reconciles afterwards.

### 9.7 Upload, retrieve, update, delete (API operations)

| Operation | Drive API call(s) | Notes |
|-----------|-------------------|-------|
| **Upload** (user drops a file) | `files.create` (multipart for <5 MB; **resumable** for ≥5 MB) into the correct slot folder | The web app uploads **directly to Drive** via a short-lived, folder-scoped upload credential (the API mints a time-boxed token for the target folder only — the browser never gets a whole-Drive token). On completion, the app's `change` detection (poll or push, §9.8) registers the file in `drive_documents` and enqueues processing. Direct upload keeps large files off our servers entirely (zero-storage in the strongest sense). |
| **Retrieve** (for processing) | `files.get` (alt=media) by worker | Into tmpfs under a job-scoped dir; SHA-256 on ingest; **TTL-burned** after the pipeline (§9.10) |
| **Metadata sync** | `files.list` (paginated, `fields=` minimized) | Compare `md5Checksum`/`modifiedTime` against `drive_documents` → detect adds/changes/trashes |
| **Update** (user replaces a doc) | new file in same slot + old file trashed (or kept, user's choice) | `document_versions` row added; reprocessing enqueued; old AI outputs marked superseded |
| **Delete** (user removes from Drive) | user action in Drive | sync detects trash → `status='trashed'`; platform data (chunks, facts) **retained** (it's derived data, still useful) but flagged "source unavailable"; if the user deletes via the app UI, we call `files.delete` on their behalf (with confirmation) |
| **Export** | `files.get` batch → zip in temp store → expiring URL | Data portability (DPDP right) — §22.7 |

### 9.8 Quotas, rate limits & failure handling

**Google Drive API default quotas** (project-level, verified against Google docs at design time; re-verify at Phase 2):
- ~10,000 queries/day/project, ~500 queries/sec/project, ~6,000 queries/min/user.
- Uploads/downloads have separate bandwidth-based limits.

**Engineering responses:**
1. **Batching:** `files.list` uses pagination with maximal page size; metadata checks use `batch` requests where possible; the sync sweep is incremental (`modifiedTime > last_sync`), not full-tree, except on reconnect.
2. **Client-side rate limiter:** Redis sliding-window per (connection, endpoint-class) + global project budget tracker; jobs that would exceed budget park in queue (not fail).
3. **Backoff:** exponential with jitter on 429/5xx; honor `Retry-After`; max 5 attempts, then `drive_sync_logs.errors` + `ai_jobs.error_code='drive_quota'` + user-visible "sync will retry shortly".
4. **Push notifications (optional, [O]):** Drive changes via Pub/Sub webhooks replace polling for connected users above a threshold — reduces query spend.
5. **Failure isolation:** Drive failures degrade gracefully — case management, chat, and lawyer search keep working; only upload/sync/processing wait.

### 9.9 Multiple accounts, disconnection, recovery

- **Multiple Google accounts per user:** `drive_connections` is 1—N per user (unique on `user_id + google_subject`). Each case pins one connection (`cases.drive_connection_id`); the UI shows which account a case lives in. A user can run case A on their personal account and case B on a family account.
- **Disconnect:** user-initiated (Account → Drive → Disconnect) or detected (§9.6). Effects: tokens destroyed (§9.5), cases using that connection show "Drive offline" (metadata still browsable; uploads/processing paused); **no automatic deletion of platform data**.
- **Recovery:** reconnect (OAuth again) → full-tree rescan (`trigger='reconnect'` sync) → diff Drive reality vs `drive_folders`/`drive_documents` → repair: recreate missing folders, re-register files, mark genuinely-lost files `unavailable`, log everything in `drive_sync_logs`. Recovery is idempotent and safe to run repeatedly.
- **Account recovery (Google-side):** if the user loses their Google account, the platform cannot restore Drive access (by design — the account is theirs). The user's *derived* data (facts, summaries, conversations) remains in MySQL; a new Drive connection can be attached and cases re-populated with new uploads. This asymmetry (derived data survives, originals don't) is stated plainly in the Terms (§22.6).

### 9.10 Temporary processing hygiene (avoiding unintended persistent storage)

The Master Request explicitly requires designing temp processing so it **cannot become persistent storage**:

| Surface | Control |
|---------|---------|
| **Download location** | tmpfs (`/dev/shm`-backed) job dir, per-job subdirectory; **never** on the persistent volume; container restart wipes it |
| **Lifetime** | hard TTL: dir deleted at job end (finally-block) **and** by a beat sweeper after 1 h regardless (defense in depth); OCR intermediates (page images) deleted immediately after text extraction |
| **Memory** | extraction streams in chunks; no whole-document objects held beyond the pipeline stage that needs them |
| **Logs** | structured logs record **metadata only** (file id, size, page count, timings, error codes) — a lint rule + log-redaction middleware guarantees no document content or user PII strings enter logs |
| **Caches** | Redis caches hold metadata/summaries (already-persisted data), never raw bytes; TTLs everywhere |
| **AI inputs** | prompts contain only the necessary excerpts (chunked, §14.4); the model provider is contractually a processor; no training on our data (provider ToA check, §22.4) |
| **Error paths** | exceptions carry sanitized payloads; stack traces never embed file content |
| **Crash scenario** | worker killed mid-job → tmpfs dir orphaned → container restart or TTL sweeper removes it; the job is re-queued from `ai_jobs` state (idempotent) |
| **Backups** | backup jobs explicitly exclude tmpfs (it isn't on the backed-up volume); MySQL backups contain only derived data |
| **Verification** | a quarterly "zero-storage audit" job scans the persistent volume for document-like files (magic-byte sniff) and alerts if any are found (§27.7) |

**Net effect:** the only durable copies of document *content* on our side are **derived** (extracted text in `document_chunks`, snippets in `extracted_metadata.source_span`, conversation text) — which is the agreed retention surface (A-15, O-4), governed by consent, retention, and deletion policies (§22.7). Originals exist only in the user's Drive.

---

## 10. Case Classification

### 10.1 Model (tables in §8.2)

```
case_divisions (main)          case_categories (sub)         case_subcategories (optional depth)
┌──────────────┐               ┌──────────────────┐          ┌──────────────────┐
│ civil        │◄──┐   ┌──►│ family             │◄─┐  ┌─► custody              │
│ criminal     │◄──┼───┤   │ labour             │  ├─► maintenance            │
└──────────────┘  │  │   │ consumer             │  │   └──────────────────────┘
                  │  │   │ property             │  │
                  │  │   │ contract             │  │
                  │  │   │ motor_accident       │  │
                  │  │   │ employment           │  │
                  │  │   │ criminal_complaint   │  │
                  │  │   └──────────────────────┘  │
                  │  └── case_category_divisions ──┘   (many-to-many)
                  └────────────────────────────────────
```

- **Divisions** (M-9): `civil`, `criminal` seeded; admin-extensible.
- **Categories** (M-9): `family`, `labour`, `consumer` seeded at launch; `property`, `contract`, `motor_accident`, `employment`, `consumer_complaint`, `criminal_complaint` are **ready-to-activate** seeds (admin flips `is_active`) — the Master Request's future list requires zero code changes.
- **Multi-division assignment:** `case_category_divisions` is many-to-many with per-assignment notes. *Family* → civil + criminal; *Labour* → civil + criminal; *Consumer* → civil (criminal limb optional, admin's call). **Nothing is hardcoded to "both".**
- **Case creation picks:** the user picks a category; the UI then offers that category's divisions (one or two) and the user confirms the division (or the system pre-selects the single one). `cases.division_id` + `cases.category_id` (+ optional `subcategory_id`) are stored.

### 10.2 Admin configurability (no code changes)

| Action | How |
|--------|-----|
| Add a category | Admin → Case categories → New (code, name, description, typical documents, playbook link, divisions). Immediately available to new cases. |
| Add a subcategory | Nested under a category; depth ≤ 3. |
| Change division membership | Edit the category's division checkboxes; existing cases are **not** retroactively changed (their snapshot stands); new cases use the new mapping. |
| Retire a category | `is_active=0`; hidden from new cases; existing cases and their reports unaffected (historical integrity). |
| Attach a playbook | Link `case_categories.playbook_id`; the category's intake steps + missing-doc expectations update for new cases. |
| Localize names | `case_division_names`/`case_category_names` [E] tables (i18n rows) — added in Phase 3 when FR content lands. |

Every admin change writes `audit_logs` (who/what/when) and bumps nothing else — the category tree is read live from MySQL (cached in Redis, invalidated on change).

### 10.3 Case creation workflow

```mermaid
flowchart TD
    A["Citizen: 'New case'"] --> B["Pick category<br/>(Family / Labour / Consumer / …)"]
    B --> C["System offers the category's divisions<br/>(Civil and/or Criminal)"]
    C --> D["Confirm division + optional subcategory"]
    D --> E["Title + summary + primary language"]
    E --> F["Select court (optional, later editable)<br/>level → court → bench if HC/SC"]
    F --> G["Confirm Drive account<br/>(which Google account hosts this case)"]
    G --> H{"Consent current?<br/>(platform + ai_processing)"}
    H -- no --> I["Terms screen: read, checkbox, accept<br/>(versioned, timestamped, audited)"]
    I --> H
    H -- yes --> J["TXN: insert cases (status=draft)<br/>+ case_events(case_created)<br/>+ case_playbook_state (pin playbook version)"]
    J --> K["Job: drive.bootstrap_tree<br/>(create case folder subtree in Drive)"]
    K --> L["Dashboard: case card appears<br/>'Upload documents' CTA"]
    L --> M["Playbook steps visible<br/>(First-10-Minutes for accident/medical)"]
```

**Notes:** (a) court selection is skippable — many citizens don't know their court yet; `cases.court_id` is nullable and the case works fine until filing. (b) The consent gate is **before** the commit (M-13): no case with documents can exist without current consent. (c) Folder bootstrap is async but fast; the UI shows "preparing your case folder…" until `drive_folders` rows flip to `created`.

---

## 11. Court Hierarchy

### 11.1 The structural rule (M-10)

**Level ≠ bench.** The schema separates them cleanly (§8.6):

- `court_levels`: **Magistrate → Sessions → High Court → Supreme Court** (ordinal 1–4). Magistrate + Sessions carry `judiciary_branch='subordinate'` — the subordinate judiciary is a first-class attribute, not an afterthought.
- `court_bench_types`: **Single Bench / Division Bench / Larger Bench** — a *configuration* of how a court sits, with `min_judges` and `applies_to_level_id` (benches are meaningful for High Courts and the Supreme Court; subordinate courts are single-judge at launch).
- A **case** references a court (`case_court_assignments.court_id`) and, for HC/SC matters, a bench type (`bench_type_id`, nullable). A Division Bench of the Madras High Court is *one court row + one bench-type annotation*, never a phantom "court level".

### 11.2 Registration, jurisdiction, and the Indian map

| Question | Answer |
|----------|--------|
| How are courts registered? | Admin → Court management: name, level, state/district, parent court (appeal path), seat, jurisdiction note. Bulk import (CSV) for the district-court wave. |
| Geographic jurisdiction mapping? | `courts.state_id` / `district_id` tie each court to the gazetteer (§8.5). A district court "covers" its district by construction; a High Court's coverage is `jurisdiction_note` + `state_id` (multi-state HCs list both, e.g., Madras HC → TN + Puducherry via `hc_group_code` + notes). |
| Case ↔ court association? | `case_court_assignments` (one or more per case: originating, appellate, transfers) with the court's local case number, status, next hearing, and bench type. |
| Bench selection? | When the assigned court is HC/SC, the UI offers bench types (Single/Division/Larger) — free text for the actual judges goes in `next_hearing_note`. Subordinate courts: no bench picker (single judge). |
| High Court benches represented? | Each HC seat = a `courts` row (multi-seat HCs share `hc_group_code`); bench *types* are annotations on assignments, and individual named benches ("Justice X's bench") live in `next_hearing_note` (free text — bench composition changes weekly; modeling it rigidly would rot). |
| All Indian High Courts? | All 25 HCs (28 seat rows) seeded at launch — a one-time data task. The schema is state-driven, so adding any court anywhere is an admin action. |
| Supreme Court? | One row: `level=supreme_court`, `state_id=NULL` (pan-India), no parent. Bench types apply (Single/Division/Larger — the SC's Constitution Bench is a "Larger Bench" superset; `min_judges` captures the essence, notes carry precision). |
| State-specific info? | `jurisdiction_note`, `established_year`, seat rows, and (later) per-state limitation-rule variants in `deadline_rules.jurisdiction_code` (`in_tn`, `in_karnataka`, …). |

**Anti-flattening guarantee:** the appeal path is explicit (`parent_court_id`), the branch is explicit (`judiciary_branch`), and no query can return a "Division Bench" as a court level — the types simply don't share a table.

### 11.3 Court classification diagram

```mermaid
flowchart LR
    subgraph LEVELS["court_levels (4)"]
        MG["Magistrate<br/>(subordinate)"]
        SS["Sessions<br/>(subordinate)"]
        HC["High Court"]
        SC["Supreme Court"]
    end
    subgraph BENCHES["court_bench_types (3)"]
        SB["Single Bench<br/>(min 1)"]
        DB["Division Bench<br/>(min 2)"]
        LB["Larger Bench<br/>(min 3)"]
    end
    HC -. "applies_to" .-> DB
    HC -. "applies_to" .-> LB
    SC -. "applies_to" .-> DB
    SC -. "applies_to" .-> LB
    MG --> SS --> HC --> SC
    subgraph COURTS["courts (instances)"]
        C1["Chennai District Court<br/>(magistrate-level, TN)"]
        C2["Chennai Sessions Court<br/>(TN)"]
        C3["Madras High Court<br/>(seats: Madras, Puducherry)"]
        C4["Supreme Court of India"]
    end
    MG -- "level" --> C1
    SS -- "level" --> C2
    HC -- "level" --> C3
    SC -- "level" --> C4
    C1 -- "parent_court_id" --> C2
    C2 -- "parent_court_id" --> C3
    C3 -- "parent_court_id" --> C4
    subgraph ASSIGN["case_court_assignments"]
        A1["Case 91-TN-CIV-261230-0001-RENT-REFUND<br/>court=C2, bench=NULL<br/>OS No. 1234/2026"]
        A2["Same case, appealed<br/>court=C3, bench=DB<br/>(Division Bench)"]
    end
    C2 -- "hears" --> A1
    C3 -- "hears" --> A2
    DB -- "bench_type_id" --> A2
```

---

## 12. Lawyer Registration

### 12.1 Registration & onboarding flow

```mermaid
flowchart TD
    A["Lawyer visits 'Become a partner'<br/>(public page)"] --> B["Register account<br/>(email + password, role=lawyer)"]
    B --> C["Profile: name, photo, bio,<br/>languages, years, courts practiced"]
    C --> D["Qualifications<br/>(degrees + certificate upload to own Drive)"]
    D --> E["Practice areas<br/>(pick from taxonomy, ≤10, mark primary)"]
    E --> F["Locations<br/>(add offices: address → geocode →<br/>pin to locality/city/district/state; multiple allowed)"]
    F --> G["Verification submission<br/>(bar registration no. + council + certificate)"]
    G --> H{"Admin review<br/>(manual, O-7)"}
    H -- "info requested" --> G
    H -- "rejected" --> I["Lawyer notified with reason<br/>(can re-submit)"]
    H -- "approved" --> J["verification_status=verified<br/>visible in Recommended section<br/>(if is_visible=1)"]
    J --> K{"Wants Premium?"}
    K -- no --> L["Remains Recommended<br/>(location-based ranking)"]
    K -- yes --> M["Select premium plan<br/>(pricing_plans, O-3)"]
    M --> N["Razorpay order → pay<br/>(UPI/card)"]
    N --> O{"Webhook: captured?"}
    O -- "failed" --> P["Retry / change method<br/>(premium_status stays pending_payment)"]
    O -- "captured" --> Q["TXN: payments row +<br/>lawyer_subscriptions(active) +<br/>lawyers.premium_status=active +<br/>audit log"]
    Q --> R["Appears in Premium section<br/>(labeled 'Premium')"]
```

### 12.2 Verification (launch: manual)

- Evidence (bar certificate, ID) is uploaded to the **lawyer's own Drive** (zero-storage applies to lawyers too); the admin reviews via a time-boxed, folder-scoped read grant (`drive_permissions` row, `grantee_type='user'`, admin id, `permission='view'`, `expires_at` 72 h) — the admin never receives a copy.
- `lawyer_verification` rows record each check (`bar_registration`, `kyc_identity`, `photo_match`, `experience`) with status, reviewer, and note.
- **Verified ≠ expert** (M-8 spirit): verification proves *identity and enrollment*, and is displayed as "Bar-verified" — a factual badge, never a quality score.
- Re-verification cadence: annual (configurable); `verification_expires_at` sweep downgrades `verified → expired` (the lawyer stays listed but loses the badge).

### 12.3 Locations & multiple practice sites

- Each `lawyer_locations` row: label, address, gazetteer pin (locality→city→district→state), exact `POINT`, optional `serves_radius_km`.
- Geocoding at entry: address → gazetteer match (locality/city name match + centroid) with manual pin-drop fallback on a map (the lawyer confirms the pin — accuracy is their incentive, since it drives their discovery).
- Multiple locations: unlimited rows; `is_primary` marks the default. A lawyer practicing in Anna Nagar (Chennai) *and* visiting Ariyalur (district) registers both; the search engine (§13) uses **all** active locations.

### 12.4 Premium status lifecycle (payment-linked, M-8)

**The invariant:** `lawyers.premium_status='active'` **iff** there exists a `lawyer_subscriptions` row with `status='active'` and `expires_at > now`. Maintained transactionally at payment events and by the daily sweep.

| Event | Premium status | Listing effect |
|-------|----------------|----------------|
| Registration fee paid (webhook `captured`) | `none → active` (same TXN as `payments` + `lawyer_subscriptions.active`) | Enters **Premium section** immediately (labeled "Premium") |
| Renewal paid before expiry | `active` (continues, `expires_at` extended) | Uninterrupted Premium presence |
| Expiry (no renewal) | `active → expired` (sweep at T-0; reminder at T-7) | **Drops out of Premium section; remains in Recommended section** (they are still a registered, verified lawyer — location-based discovery continues) |
| Refund issued | `→ refunded` (webhook-triggered, immediate) | Removed from Premium **immediately**; Recommended unaffected |
| Admin suspension (conduct/complaint) | `→ suspended` | Removed from **both** sections; enquiries frozen; appealable (audit-logged) |
| Lawyer cancels auto-renew | stays `active` until `expires_at`, then `expired` | Graceful |

**Why drop-to-Recommended instead of delisting on expiry:** the lawyer's profile, verification, and locations are still valuable and truthful; the *paid placement* lapses, not the *existence*. This is the honest reading of "Premium status must be linked to verified payment and subscription validity" — validity governs the paid section only.

### 12.5 Lawyer data & privacy notes

- Lawyer profiles are **professional marketing data** (the lawyers consent to public display via their registration terms) — distinct from citizen PII; DPDP duties still apply (accuracy, access, correction, deletion on account closure).
- A lawyer's **enquiry inbox** reveals citizen case excerpts only after the citizen's `lawyer_contact` consent (M-13 purpose) — the consent row is stored on the enquiry (`lawyer_enquiries.consent_ref`).
- Lawyer account deletion: profile hidden, enquiries retained (financial/legal records, PII-redacted), Drive tokens destroyed.

---

## 13. Premium & Recommended Lawyer Engine

### 13.1 The two-section contract (M-8)

The lawyer-discovery screen has **exactly two sections, in this order**:

1. **Premium Lawyers** — lawyers with an *active* premium subscription, ranked by the composite score (§13.4), **filtered by geographic relevance and practice-area match** (a distant, irrelevant paid lawyer is not shown — M-8: "Location should still be considered for Premium Lawyers").
2. **Recommended Lawyers** — all other visible, verified (or verification-pending with a clear badge) lawyers, ranked by the same engine without the premium gate.

**Display rules (hard requirements):**
- Every Premium card carries a visible **"Premium"** label (sponsored-placement disclosure). The label is non-removable UI, not a data flag the lawyer can hide.
- Nowhere in the UI is payment presented as expertise: the Premium label is styled as a *placement* indicator ("Premium partner"), while **verification** ("Bar-verified ✓") and **profile completeness** are the quality signals. Copy is reviewed against this rule in the UX checklist (§27).
- If the Premium section has fewer than 3 relevant lawyers, it shows what exists (no padding from Recommended); if zero, the section collapses with a line ("No Premium partners match this search yet") and Recommended leads.

### 13.2 Geographic discovery (M-7.4)

Search inputs, in decreasing specificity (each maps to a gazetteer resolution step):

| Input | Example | Resolution |
|-------|---------|-----------|
| Locality | "Anna Nagar" | `localities.name` match (FULLTEXT + centroid) → radius search from locality centroid |
| City | "Chennai" | `cities.centroid_point` → radius search (default 15 km, user-adjustable) |
| District | "Ariyalur", "Perambalur" | `districts.centroid_point` → larger radius (default 30 km) |
| State | "Tamil Nadu" | state-level list, sorted by population-band-weighted city clusters |
| Radius | "near me, 10 km" | device/click location → `ST_DistanceSphere` |

**Core geo query** (SPATIAL-indexed, §8.5.10):

```sql
SELECT l.id, l.full_name, ll.point,
       ST_DistanceSphere(ll.point, POINT(:lat, :lng)) / 1000 AS dist_km
FROM lawyers l
JOIN lawyer_locations ll ON ll.lawyer_id = l.id AND ll.is_active = 1
WHERE l.is_visible = 1
  AND l.segment = 'citizen'
  AND ll.point IS NOT NULL
  AND MBRContains(
        ll.point,
        ST_BufferGeodetic(POINT(:lat,:lng), :radius_m, 4326))
ORDER BY dist_km
LIMIT 200;
```

(`MBRContains` on the SPATIAL index prunes candidates; `ST_DistanceSphere` gives true distance. The 200-row cap bounds in-memory scoring.)

**Multi-location lawyers:** a lawyer qualifies if **any** active location is in range; the distance used is the minimum across their locations; the card shows the nearest office ("Anna Nagar office · 1.2 km").

**Fallbacks:** unknown locality → city centroid; city with no lawyers → district; district → neighboring districts (gazetteer adjacency [E]); state → all, clustered by city.

### 13.3 Specialization matching

- The case's `category_id` maps to practice areas via `practice_areas.maps_to_category_id` (e.g., case category `consumer` ↔ practice area `consumer`).
- A lawyer matches on: (a) primary practice area = mapped area (weight ×2), (b) any listed practice area = mapped area, (c) parent-area match (e.g., `criminal` parent matches `criminal_complaint` sub-area).
- No case selected (generic search): the user picks a practice-area chip; same logic.

### 13.4 Ranking score (composite, versioned)

**Score = Σ (weight_i × component_i)**, components normalized 0–1. Launch weights (v1, stored in `system_settings.recommendation.weights_v1` so they are tunable without deploys and every `lawyer_recommendations` row records the version used):

| Component | Weight | Signal |
|-----------|--------|--------|
| `geo` | 0.35 | distance decay: `max(0, 1 − dist_km / radius_km)`; multi-location uses nearest |
| `specialization` | 0.25 | primary-area match 1.0, secondary 0.6, parent 0.3, none 0.0 |
| `verification` | 0.15 | verified 1.0, submitted 0.4, none 0.1 |
| `completeness` | 0.15 | `lawyer_profiles.profile_completeness / 100` (photo, bio, quals, locations, languages) |
| `availability` | 0.10 | `accept_enquiries=1` and availability_note present 1.0, else 0.5 |

**Section gating:** Premium section = `premium_status='active'` ∧ score ≥ 0.2 (relevance floor — paid but irrelevant lawyers are suppressed, per M-8); Recommended section = everyone else visible, same score, same floor.
**Ordering:** score DESC, tie-break `dist_km ASC`, then `completeness DESC`. Page size 20, keyset pagination.
**Caching:** results cached in Redis per (query-hash, engine-version) for 5 min — lawyer status changes (suspension, premium lapse) invalidate via key pattern; a suspended lawyer never appears from cache (suspension writes a Redis "tombstone" key checked at render).

### 13.5 Discovery flow

```mermaid
flowchart TD
    A["Citizen: 'Find a lawyer'"] --> B["Location input<br/>(Anna Nagar / Chennai / Ariyalur / …)"]
    B --> C["Gazetteer resolution<br/>(locality → city → district → state)"]
    C --> D["Practice-area input<br/>(from case category or chip)"]
    D --> E["Geo query (SPATIAL)<br/>candidates ≤ 200, dist_km"]
    E --> F["Specialization join<br/>(practice_areas ↔ case category)"]
    F --> G["Composite score (weights v1)<br/>geo·spec·verification·completeness·availability"]
    G --> H{"Split by<br/>premium_status"}
    H -- "active premium ∧ score ≥ floor" --> I["SECTION 1: Premium Lawyers<br/>(labeled 'Premium', ranked by score)"]
    H -- "all others visible ∧ score ≥ floor" --> J["SECTION 2: Recommended Lawyers<br/>(ranked by score, 'Bar-verified' badges)"]
    I --> K["Event logged: lawyer_recommendations<br/>(params, breakdown, rank, engine_version)"]
    J --> K
    K --> L["User opens profile → 'Connect'<br/>(requires lawyer_contact consent)"]
    L --> M["lawyer_enquiries row<br/>→ lawyer inbox + notification"]
```

### 13.6 Admin oversight (Recommendation management, §18)

- **Weights editor:** change `recommendation.weights_vN` (new version, old preserved) → A/B possible (split by user-id hash, both logged).
- **Placement audit:** any lawyer's appearance history (`lawyer_recommendations` by lawyer) — "was this lawyer shown fairly?" is answerable per event with the full score breakdown.
- **Manual adjustments:** admin can *suppress* a lawyer from results (suspension) or *pin* a verified lawyer to the top of Recommended for a locality (rare, audited, time-boxed, labeled "Featured" — never disguised as organic).
- **Metrics:** impression → profile-open → contact conversion per section; premium fill-rate per city (the supply-planning signal for sales).

---

## 14. AI Document Processing

### 14.1 Pipeline overview

```mermaid
flowchart TD
    A["1. Document lands in Drive<br/>(user upload or app-assisted upload)"] --> B["2. Sync detects new file<br/>(md5/metadata diff)"]
    B --> C["3. drive_documents row registered<br/>(status=queued)"]
    C --> D["4. Consent check<br/>(ai_processing consent current?)"]
    D -- no --> D1["Hold: 'enable AI processing to continue'"]
    D -- yes --> E["5. Job: extract<br/>(worker downloads to tmpfs, SHA-256)"]
    E --> F{"Format?"}
    F -- "PDF, text layer" --> G["Native extraction<br/>(PyMuPDF, page-aware)"]
    F -- "PDF, scanned" --> H["OCR (PaddleOCR ta+en)<br/>page images → text → burn images"]
    F -- "Image" --> H
    F -- "Word/Excel/PPT" --> I["Office parsers<br/>(python-docx etc.)"]
    F -- "Audio" --> J["STT (provider) → transcript"]
    F -- "Video" --> K["ffmpeg: audio track → STT<br/>+ keyframes → OCR/multimodal read"]
    F -- "Chat export" --> L["Structured parser<br/>(WhatsApp txt/zip)"]
    G --> M["6. Chunking (page-aware,<br/>~512 tokens, 128 overlap)"]
    H --> M
    I --> M
    J --> M
    K --> M
    L --> M
    M --> N["7. document_chunks rows<br/>(+ FULLTEXT index)"]
    N --> O["8. Classify (task: classify_document)<br/>doc type + category + language + confidence"]
    O --> P["9. Analyze (task: extract_facts)<br/>metadata, facts, timeline proposals,<br/>risk flags, open questions"]
    P --> Q["10. Citation gate<br/>(every fact → source doc+page;<br/>fail → needs_review, no silent persist)"]
    Q -- pass --> R["11. Persist derivatives<br/>(extracted_metadata, facts, document_analysis)"]
    Q -- fail --> S["needs_review=1<br/>(human checkpoint, §14.9)"]
    S --> R
    R --> T["12. Case-level tasks (incremental)<br/>case summary update, timeline merge,<br/>missing-doc check vs playbook"]
    T --> U["13. Temp burn<br/>(tmpfs dir deleted; TTL sweeper backstop)"]
    U --> V["14. Dashboard: document card 'processed'<br/>+ case progress tick + notification"]
```

### 14.2 Format handling detail

| Input | Path | Notes |
|-------|------|-------|
| **PDF (born-digital)** | PyMuPDF text extraction, per-page | Fast path; page boundaries preserved in chunks |
| **PDF (scanned)** | Render pages → PaddleOCR (ta+en) → text | Page-level quality score; `pages_degraded` recorded; low-quality pages flagged `needs_review` |
| **Images (JPG/PNG/HEIC)** | HEIC→JPEG transcode → OCR or multimodal read | Phone photos are the #1 citizen input; exif (date/location) captured as metadata (location stripped from stored metadata by default — privacy, §22.4) |
| **Scanned documents (any)** | OCR with language auto-detect (ta/en/ta+en) | PaddleOCR primary; Tesseract (`tam`+`eng` traineddata) fallback; both scores recorded in `extraction_runs` |
| **Word/Excel/PPT** | python-docx / openpyxl / python-pptx | Tables flattened to structured rows (amounts, dates survive) |
| **Audio** | ffmpeg normalize → STT provider (O-1 class) | Transcript chunked like text; speaker diarization [O] |
| **Video** | ffmpeg: audio → STT; keyframes (scene-change sampling) → OCR/multimodal | Dashcam/accident footage: frames + transcript both indexed; the video itself stays in Drive |
| **Chat exports** | WhatsApp/Telegram export parsers (txt/zip) | Messages → structured rows (sender, timestamp, text); timestamps feed the timeline directly |
| **Large documents** | Streaming chunked extraction; per-page jobs for >100-page PDFs | A 200-page scanned PDF = 200 OCR subtasks, parallel within the worker pool, progress aggregated |

### 14.3 Orchestration (task catalog, §6.4)

Each stage 8–12 above is a **task** (`ai_tasks` row): versioned prompt template (code ref + git sha), output schema (Pydantic), model profile, token budget, citation requirement. Runs are logged in `ai_calls` (tokens, latency, cost, outcome). **Provider-agnostic:** the `ModelProvider` interface speaks OpenAI-compatible chat; swapping licensed endpoint ↔ commercial API is a `system_settings` change.

### 14.4 Chunking & context management

- **Chunking:** page-aware; target ~512 tokens, 128-token overlap; chunk boundaries never split a sentence mid-way when avoidable; each chunk carries `page_start/page_end` (the citation substrate).
- **Context assembly (deterministic order):** system prompt (role, disclaimers, output contract) → case context block (case title, division/category, status, top facts, open questions — from persistent memory, §15) → retrieved chunks (top-k, case-scoped) → user question. Token budget enforced; overflow drops lowest-relevance chunks first (never the case context block).
- **No model-side memory:** every conversation turn re-assembles context from MySQL (§15) — the model is stateless by design (B-9).

### 14.5 Multilingual (Tamil + English at launch)

- **Detection:** per-document language detection (fastText-class classifier) → `language_detected`; mixed documents (`ta+en`) are common (Tamil agreements with English clauses) — OCR runs both languages.
- **OCR:** PaddleOCR ships Tamil support; benchmark gate (§27.5): ≥90% character accuracy on the golden set of 200 scanned Tamil documents before launch sign-off; below threshold → Tesseract fallback + `needs_review` on affected pages.
- **Prompts:** task templates are bilingual-aware (instructions in English, examples in both languages; output language = case's `language_primary`).
- **Hindi/French:** schema-ready (`language_detected` is open); content work, not architecture work.

### 14.6 Hallucination prevention (defense in depth)

| Layer | Mechanism |
|-------|-----------|
| **Prompt contract** | "Answer only from the provided chunks. If the answer is not in the chunks, say so. Cite chunk ids." (structured output, not free text) |
| **Citation gate** | Post-validation: every fact/claim in the output must reference an existing chunk id (→ doc + page); uncited claims are **rejected** (the run is marked `gate_rejected`, retried once with tighter instructions, then parked to `needs_review`) |
| **Grounding check** | Sampled claims are re-checked by a second cheap call ("does chunk X contain this claim?") — disagreement → flag |
| **Confidence scoring** | Every AI output carries `confidence` (model-reported + gate-derived); below floor (0.6) → `needs_review`, never auto-accepted |
| **Deterministic core** | Deadlines, arithmetic, and status transitions are **code-computed** (rules tables), never model-computed; the model explains, never computes |
| **Human checkpoints** | `needs_review` items surface in the citizen UI ("AI is unsure about X — please confirm") and in the admin QA queue; facts stay `proposed` until the user confirms (§8.4.8) |
| **Traceability invariant** | Nightly audit job: every `facts` row has ≥1 source doc in its case; every `ai_summaries.citations` entry resolves; violations page the team (B-8) |
| **Disclaimers** | Every AI artifact renders with "AI-generated — not legal advice; verify with a qualified lawyer" (§22.9) |

### 14.7 Retrieval (within-case)

Per §7.6: **structured + FULLTEXT keyword at launch**; semantic (Redis Stack vectors) deferred behind the `RetrievalStore` interface, benchmark-gated. Retrieval is always **case-scoped** (the `case_id` equality is in the WHERE clause — the security boundary, not a filter after the fact).

### 14.8 Error recovery

| Failure | Behavior |
|---------|----------|
| Download fails (Drive) | Retry ×3 backoff; then `status='unavailable'`, user notified; re-sync on next sweep |
| OCR low quality | `quality_score` low → `needs_review`; user offered "upload a clearer copy" (creates `document_versions` v2, reprocesses) |
| Model timeout / 5xx | Task retry (max 3, backoff+jitter); provider fallback if configured; else job `failed` with honest UI state |
| Gate rejection twice | Park to `needs_review` (human decides); the document is still usable (metadata, search) |
| Worker crash mid-job | Reaper (beat, every 5 min): jobs `running` > 2× median duration → `failed` → auto-requeue (idempotent `job_key`); tmpfs orphan burned |
| Partial extraction (some pages OK) | `status='partial'`; good pages indexed; bad pages flagged; user can re-upload the bad pages as a new version |

### 14.9 Human review & disclaimers

- **Citizen checkpoints:** (1) fact confirmation (propose → confirm/dispute), (2) timeline verification (each curated line is confirmable), (3) report review before purchase ("here's what the report will contain"), (4) "AI is unsure" banners.
- **Lawyer-review checkpoints:** the report's final page is a designated "reviewed by" block — a lawyer can co-sign (a later feature, O-5); at launch the senior-review tier (₹499, B-4) is a human lawyer reviewing the AI report and annotating it — the product's explicit "AI prepares, a human verifies" line.
- **Disclaimer placement:** chat responses, document cards, summaries, reports, and the terms themselves all carry the AI-not-advice disclaimer; the legal limits of disclaimers are analyzed in §22.9 (a disclaimer does not cure a defective process — it allocates risk, and only partially).

### 14.10 Report rendering & delivery

- Report content is structured JSON in MySQL (`reports.sections`); the PDF is **rendered on demand** by a worker (HTML→PDF) into the **short-lived temp store** (tmpfs/object bucket, 24 h lifecycle, expiring signed URL). The PDF is a *delivery artifact*, not a stored asset — re-renderable forever from MySQL.
- Watermarking: free-tier previews are watermarked (B-4); paid reports carry a subtle authenticity footer (report id + generation timestamp) for verification.

### 14.11 Cost accounting

Every `ai_calls` row carries `cost_units`; `usage_ledger` aggregates per user/case. This powers: (a) free-tier metering ("you've used X of your free allowance"), (b) per-case cost dashboards (admin), (c) the break-even model (B-4 economics: ~₹100/client AI cost anchor from the business plan), (d) anomaly alerts (a runaway job burns budget → auto-cancel at 5× median cost for the task).

---

## 15. Persistent Case Memory

### 15.1 The requirement (M-12)

> "What did we discuss yesterday?" — the AI must answer from the case's authorized history, **without reprocessing every original document**.

### 15.2 The five planes (adapted from the prior design to MySQL)

| Plane | Tables | What it holds | Lifetime |
|-------|--------|---------------|----------|
| **1. Case data** | `cases`, `case_playbook_state`, `case_participants`, `case_court_assignments` | identity, classification, status, court, progress | with the case |
| **2. Extracted facts** | `facts`, `fact_sources`(via JSON), `fact_conflicts`, `fact_corrections`, `extracted_metadata` | the case's atomic, citable truths | with the case (O-4) |
| **3. Conversations** | `conversation_sessions`, `conversation_messages` | message history + rolling summaries | with the case |
| **4. Document index** | `drive_documents`, `document_chunks`, `extraction_runs` | searchable extracted text (derived), not originals | with the case (O-4) |
| **5. AI outputs** | `ai_summaries`, `reports`, `deadlines`, `case_timelines` | generated, accepted artifacts | with the case |

**Key principle:** planes 2–5 are **durable structured state in MySQL** — queryable, filterable, citable. The model never "remembers"; it *reads*.

```mermaid
flowchart LR
    subgraph P1["Plane 1 — Case data"]
        CS["cases<br/>classification · status · court · case number"]
        PB["case_playbook_state"]
        PA["case_pending_actions"]
    end
    subgraph P2["Plane 2 — Extracted facts"]
        FT["facts<br/>atomic, citable truths"]
        FC["fact_conflicts / fact_corrections"]
    end
    subgraph P3["Plane 3 — Conversations"]
        SESS["conversation_sessions<br/>+ rolling summaries"]
        MSG["conversation_messages"]
    end
    subgraph P4["Plane 4 — Document index"]
        DD["drive_documents<br/>metadata only — no bytes"]
        CH["document_chunks<br/>searchable extracted text"]
    end
    subgraph P5["Plane 5 — AI outputs"]
        SUM["ai_summaries"]
        REP["reports / report_versions"]
        DL["deadlines · case_timelines"]
    end
    PIPE["AI pipeline §14<br/>OCR → extract → analyze"]
    PIPE --> P2
    PIPE --> P4
    PIPE --> P5
    CTX["Context assembly §15.3<br/>(case-scoped, consent-checked)"]
    P1 --> CTX
    P2 --> CTX
    P3 --> CTX
    P4 --> CTX
    P5 --> CTX
    CTX --> MODEL[("Model endpoint<br/>(stateless)")]
    MODEL --> MSG
    MODEL --> SUM
```

### 15.3 Rolling session summaries (the continuity engine)

- Each `conversation_session` maintains a `rolling_summary` (compressed context: what was discussed, decisions made, open questions, referenced docs/facts). Updated by a cheap summarization task at session end **and** incrementally every ~20 messages.
- **New session start:** context assembly pulls (a) case data block, (b) top-N confirmed facts, (c) open questions + missing docs, (d) the latest rolling summary, (e) recent messages from the last session (tail, ~20). This is why "what did we discuss yesterday?" is answered from plane 3 directly: query `conversation_sessions` by case + date range, read the rolling summary + message tail — **no document reprocessing**.
- **Deep questions** ("what does the rent agreement say about deposits?") trigger retrieval (plane 4, §14.7) — targeted, not exhaustive.

### 15.4 Reconstruct-without-reprocessing guarantees

| Scenario | Mechanism |
|----------|-----------|
| Return after a week | rolling summary + facts + status → instant context |
| "What did we discuss yesterday?" | date-range query on sessions/messages (indexed `case_id, created_at`) |
| "Which documents did we use?" | `drive_documents` by case + processing status |
| "Where are we with the case?" | `case_playbook_state.progress_pct` + open `missing_doc_register` + `deadlines` |
| New document uploaded | incremental analysis updates facts/summaries; old context is *augmented*, never recomputed from scratch |
| Original document deleted from Drive | derived planes survive (flagged "source unavailable"); context intact |

### 15.5 Privacy, retention, deletion, access control

- **Access:** case-scoped by construction — every plane table carries `case_id`; the API enforces `requester ∈ case owners` (or an explicit `drive_permissions`/enquiry grant). Cross-case retrieval is impossible by query shape (the `case_id` predicate is mandatory in the repository layer — enforced by a lint rule + integration tests, §27.3).
- **Retention:** with the case, until case deletion or account deletion (O-4: extracted text retained with the case by default; a "purge derived data" option exists in Account → Privacy for users who want minimization).
- **Deletion:** case deletion → cascade delete of planes 2–5 rows + Drive folder/files (where authorized) + `audit_logs` entry; account deletion → all cases cascade (§22.7). Financial records (`payments`, `invoices`) survive as PII-redacted legal holds.
- **Lawyer access:** contact-only at launch (O-5) — the lawyer sees the enquiry excerpt, not the memory planes; shared case view is a later, consented feature.
- **Audit:** every cross-plane read by a non-owner (e.g., admin support access) is `audit_logs`-recorded with actor, target, and reason.

---

## 16. Citizen Application Modules

Priority: **P1** = launch-critical (Phases 1–4), **P2** = launch (Phases 5–7), **P3** = later expansion. Each module: purpose · roles · screens · backend · APIs · tables · dependencies · security · priority.

| # | Module | Purpose | Roles | Frontend screens | Backend responsibilities | Key APIs | MySQL tables | Dependencies | Security | Priority |
|---|--------|---------|-------|------------------|--------------------------|----------|--------------|--------------|------------|----------|
| C1 | Registration & login | Account lifecycle: email+password, verification, reset, sessions | Citizen | Register, verify-email, login, forgot/reset, "logged in as" | Argon2id hashing, email verification tokens, session issue/revoke, rate limiting | `POST /auth/register`, `POST /auth/login`, `POST /auth/logout`, `POST /auth/verify-email`, `POST /auth/password-reset` | users, user_profiles, user_sessions, email_verifications | Email provider | Brute-force lockout (5/15 min), IP+email rate limits, session cookie flags (§22.2) | P1 |
| C2 | User profile | Identity, contact, language, home location | Citizen | Profile view/edit, phone verification | Profile CRUD, phone OTP [O], avatar via Drive | `GET/PUT /users/me/profile` | user_profiles, states, cities | C1 | PII minimization; DOB never displayed | P1 |
| C3 | Google Drive connection | OAuth connect/disconnect, multi-account, status | Citizen | Connect screen, account list, reconnect banner | OAuth flow (§9.1), token encryption (§9.5), root folder bootstrap, sync sweeps | `POST /drive/connect`, `GET /drive/callback`, `GET /drive/accounts`, `POST /drive/{conn}/disconnect`, `POST /drive/{conn}/resync` | drive_connections, drive_folders, drive_sync_logs | C1, Google | Scope minimization (§9.2), token encryption, revocation handling | P1 |
| C4 | Case creation | New case with classification + court + consent gate | Citizen | New-case wizard (§10.3) | Case commit TXN, folder bootstrap job, consent gate | `POST /cases` | cases, case_events, case_playbook_state, drive_folders | C3, C5, C6 | Consent required pre-commit (M-13); audit | P1 |
| C5 | Case classification | Browse divisions/categories/subcategories | Citizen | Category picker (cards with plain-language descriptions) | Read category tree (cached), admin-configurable | `GET /categories?division=civil` | case_divisions, case_categories, case_category_divisions, case_subcategories | Admin A6 | Public read (no PII) | P1 |
| C6 | Court selection | Pick court + bench for the case | Citizen | Court picker (level → state → court → bench if HC/SC) | Read court registry, validate bench applicability | `GET /courts?level=&state=`, `PUT /cases/{id}/court` | courts, court_levels, court_bench_types, case_court_assignments | Admin A7 | Public read | P1 |
| C7 | Case dashboard | Home: case cards, progress, next actions | Citizen | Dashboard (cards: status, progress %, next step, alerts) | Aggregated reads (progress, missing docs, deadlines, notifications) | `GET /cases`, `GET /cases/{id}/overview` | cases, case_playbook_state, missing_doc_register, deadlines, notifications | C4 | Owner-only (case_id predicate) | P1 |
| C8 | Document management | Upload/organize/replace/delete case documents | Citizen | Document grid (per slot folder), upload dropzone, replace, delete | Slot routing, direct-upload credentials, versioning, trash handling | `POST /cases/{id}/documents/upload-credential`, `POST /documents/{id}/replace`, `DELETE /documents/{id}`, `GET /documents` | drive_documents, document_versions, drive_folders | C3, C4 | Folder-scoped upload tokens; owner-only; zero-storage (§9) | P1 |
| C9 | AI document analysis | Per-document AI results: type, key points, risks, confidence | Citizen | Document detail (analysis panel, "AI unsure" flags, review actions) | Job orchestration, citation gate, needs_review workflow | `GET /documents/{id}/analysis`, `POST /documents/{id}/review` | document_analysis, extraction_runs, extracted_metadata, ai_jobs | C8, AI infra | Consent-gated; disclaimers; no raw content in logs | P1 |
| C10 | AI case summaries | Case-level + topic summaries, versioned | Citizen | Summary tab (latest accepted + history), regenerate | Summary tasks, acceptance flow, citation validation | `GET /cases/{id}/summaries`, `POST /cases/{id}/summaries/regenerate`, `POST /summaries/{id}/accept` | ai_summaries | C9 | Consent-gated; disclaimer block mandatory | P1 |
| C11 | Conversation history | Chat with the AI case assistant, persistent memory | Citizen | Chat screen (threads, citations, thumbs feedback, "what did we discuss yesterday?") | Context assembly (§15.3), streaming (SSE), rolling summaries, message persistence | `POST /cases/{id}/conversations`, `POST /conversations/{id}/messages`, `GET /cases/{id}/conversations?since=`, `GET /conversations/{id}` | conversation_sessions, conversation_messages, ai_calls | C10, §15 | Case-scoped; consent-gated; PII in messages handled per §22.4 | P1 |
| C12 | Case timeline | Curated chronology + raw events | Citizen | Timeline screen (narrative lines, verify buttons, event feed) | Timeline curation, fact linkage, event feed | `GET /cases/{id}/timeline`, `POST /cases/{id}/timeline`, `POST /timeline/{id}/verify` | case_timelines, case_events, facts | C9 | Owner edit; source linkage enforced | P1 |
| C13 | Case progress tracking | Playbook progress, missing docs, next steps | Citizen | Progress screen (checklist, missing-doc register, First-10-Minutes for accident cases) | Playbook state, missing-doc detection (playbook + AI), nudges | `GET /cases/{id}/progress`, `POST /missing-docs/{id}/resolve` | case_playbook_state, missing_doc_register, playbooks, playbook_steps | C4 | — | P1 |
| C14 | Lawyer discovery | Two-section search (Premium / Recommended) | Citizen | Find-a-lawyer (location + area inputs, two sections, cards with labels/badges/distances) | Gazetteer resolution, geo query, ranking engine (§13), event logging | `GET /lawyers/search?loc=&area=&radius=`, `GET /lawyers/{id}` | lawyers, lawyer_locations, practice_areas, gazetteer tables, lawyer_recommendations | C15, lawyer modules | Public read of lawyer marketing data; consent before contact | P2 |
| C15 | Lawyer profile & contact | View lawyer, connect with consent | Citizen | Lawyer profile (quals, locations, areas, badges), connect modal (consent + message) | Profile read, enquiry creation (consent-checked), notification to lawyer | `POST /lawyers/{id}/enquiries` | lawyer_enquiries, user_consents | C14 | `lawyer_contact` consent mandatory (M-13); PII minimization in excerpt | P2 |
| C16 | Payments | Report tiers, senior review, receipts | Citizen | Paywall (tier by doc volume), payment sheet (UPI/card), receipt, refund status | Razorpay orders, webhook reconciliation, entitlement TXN, invoices | `POST /payments/intent`, `POST /payments/webhook` (internal), `GET /payments`, `GET /invoices` | payments, subscriptions, invoices, pricing_plans, reports | Razorpay | Webhook signature verification; idempotency (§21.12); PCI via gateway (no card data touches us) | P2 |
| C17 | Notifications | In-app feed + email side-effects | Citizen | Bell menu, notification list, deep links | Notification creation, email dispatch, reminder sweeps (hearings, expiries) | `GET /notifications`, `POST /notifications/{id}/read` | notifications | Email provider | No PII in push/email subjects | P2 |
| C18 | Account settings | Sessions, password, locale, connected apps | Citizen | Settings (sessions list, logout-everywhere, password, language, Drive accounts) | Session management, password change (revoke-all), locale | `GET /users/me/sessions`, `DELETE /users/me/sessions/{id}`, `PUT /users/me/password` | user_sessions, users | C1 | MFA for sensitive actions [O] | P2 |
| C19 | Consent & privacy settings | View/withdraw consents, data export, deletion | Citizen | Privacy center (consent list with versions+timestamps, withdrawal toggles, export button, delete-account) | Consent CRUD (append-only), export job, deletion workflow (§22.7) | `GET /consents`, `POST /consents/{purpose}/withdraw`, `POST /privacy/export`, `POST /privacy/delete-account` | user_consents, deletion_requests, audit_logs | C1, C3 | The DPDP surface (§22.6); audit every action | P2 |

**Citizen module count: 19** (matches the Master Request list 1:1).

---

## 17. Lawyer Application Modules

| # | Module | Purpose | Roles | Screens | Backend | Key APIs | Tables | Dependencies | Security | Priority |
|---|--------|---------|-------|---------|---------|----------|--------|--------------|----------|----------|
| L1 | Lawyer registration | Onboard as lawyer (user role=lawyer) | Lawyer | Registration (extended: bar details), profile completion prompts | Role assignment, lawyer row creation, onboarding checklist | `POST /auth/register?role=lawyer`, `PUT /lawyers/me/onboarding` | users, lawyers | C1 | Same as C1 | P2 |
| L2 | Lawyer profile | Marketing profile management | Lawyer | Profile editor (bio, photo, languages, courts, availability) | Profile CRUD, completeness scoring | `GET/PUT /lawyers/me/profile` | lawyer_profiles | L1 | Photo handling per §12.5 | P2 |
| L3 | Professional verification | Submit + track bar verification | Lawyer | Verification status card, evidence upload, re-submit | Verification workflow (§12.2), admin review hooks | `POST /lawyers/me/verification`, `GET /lawyers/me/verification` | lawyer_verification, lawyers | L1, Admin A3 | Evidence in own Drive; time-boxed admin read grants | P2 |
| L4 | Qualification management | Degrees + certificates | Lawyer | Qualifications list/editor | CRUD + verification flags | `POST/PUT/DELETE /lawyers/me/qualifications` | lawyer_qualifications | L2 | — | P2 |
| L5 | Practice-area selection | Areas (≤10, primary flag) | Lawyer | Area picker (taxonomy chips) | CRUD, matching bridge integrity | `PUT /lawyers/me/practice-areas` | lawyer_practice_areas, practice_areas | L2 | — | P2 |
| L6 | Location management | Offices (multiple), geocoding, radius | Lawyer | Locations map editor (add office, pin, radius slider) | CRUD, geocode, gazetteer pinning | `POST/PUT/DELETE /lawyers/me/locations` | lawyer_locations, gazetteer | L2 | Pin accuracy = their incentive (§12.3) | P2 |
| L7 | Premium registration payment | Buy/renew premium | Lawyer | Premium page (plans, benefits, honest labeling), payment sheet, status | Razorpay orders, webhook → premium activation TXN (§12.4) | `POST /lawyers/me/premium/intent`, `GET /lawyers/me/premium` | lawyer_subscriptions, lawyer_payments, payments, pricing_plans | L1, Razorpay | Webhook idempotency; status invariants | P2 |
| L8 | Subscription management | Renewals, auto-renew, invoices | Lawyer | Subscription card (expiry, renew, cancel, invoices) | Auto-renew scheduling, cancellation, refunds (admin-initiated) | `PUT /lawyers/me/premium/auto-renew`, `GET /lawyers/me/invoices` | lawyer_subscriptions, invoices | L7 | — | P2 |
| L9 | Client enquiry management | Inbox of citizen enquiries | Lawyer | Enquiry inbox (list, detail, respond, decline) | Enquiry reads (owner-only), responses, status transitions | `GET /lawyers/me/enquiries`, `POST /enquiries/{id}/respond`, `POST /enquiries/{id}/decline` | lawyer_enquiries | L1, C15 | Consent ref visible; citizen PII minimized | P2 |
| L10 | Case enquiry history | Past enquiries, outcomes | Lawyer | History (filterable, conversion notes) | Read-only history | `GET /lawyers/me/enquiries/history` | lawyer_enquiries | L9 | — | P2 |
| L11 | Lawyer dashboard | Overview: status, premium, enquiries, visibility | Lawyer | Dashboard (badges, premium countdown, enquiry counts, profile health) | Aggregated reads | `GET /lawyers/me/dashboard` | lawyers, lawyer_subscriptions, lawyer_enquiries | L1 | — | P2 |
| L12 | Profile visibility controls | Hide/show, pause enquiries | Lawyer | Toggles (is_visible, accept_enquiries) | Flag updates (immediate effect on search via cache invalidation) | `PUT /lawyers/me/visibility` | lawyers | L1 | Suspension overrides (admin) | P2 |

**Lawyer module count: 12** (matches the Master Request list 1:1).

---

## 18. Admin Application Modules

All admin actions are MFA-gated (A-11), rate-limited, and write `audit_logs`. Admin app is a separate bundle (§19.3).

| # | Module | Purpose | Roles | Screens | Backend | Key APIs | Tables | Dependencies | Security | Priority |
|---|--------|---------|-------|---------|---------|----------|--------|--------------|----------|----------|
| A1 | User management | View/suspend/restore citizens, impersonate-support (scoped) | admin.super, admin.ops | User list (search, filters), user detail (cases, consents, payments), suspend dialog | User ops, suspension (revoke sessions), support view (audit-logged) | `GET /admin/users`, `POST /admin/users/{id}/suspend`, `GET /admin/users/{id}` | users, user_sessions, audit_logs | C1 | Impersonation = scoped, time-boxed, audited; no raw token access | P2 |
| A2 | Lawyer management | Lawyer roster, suspension, featured pins | admin.super, admin.ops | Lawyer list (status filters), detail (profile, locations, premium), suspend/restore | Lawyer ops, suspension (§12.4), pin management (§13.6) | `GET /admin/lawyers`, `POST /admin/lawyers/{id}/suspend`, `POST /admin/lawyers/{id}/pin` | lawyers, audit_logs | L1 | Suspension removes from both sections immediately | P2 |
| A3 | Lawyer verification | Review queue, approve/reject/request-info | admin.super, admin.ops | Verification queue (evidence viewer via time-boxed Drive grants), decision panel | Verification decisions (§12.2), badge lifecycle | `GET /admin/verification-queue`, `POST /admin/verification/{id}/decide` | lawyer_verification, lawyers | L3 | Evidence never copied to platform storage | P2 |
| A4 | Premium subscription management | Premium roster, renewals, refunds, suspensions | admin.finance | Premium table (status, expiry), refund flow (reason + approval), status overrides | Refund TXN (gateway + status flip + audit), override with reason | `GET /admin/premium`, `POST /admin/premium/{id}/refund`, `POST /admin/premium/{id}/override` | lawyer_subscriptions, payments, lawyer_payments, audit_logs | L7 | Refunds are double-checked (amount + reason); audit | P2 |
| A5 | Payment management | All payments, disputes, reconciliation | admin.finance | Payment explorer (gateway reconciliation view, failed/refunded filters), dispute notes | Reconciliation jobs, dispute handling | `GET /admin/payments`, `POST /admin/payments/{id}/dispute` | payments, invoices, audit_logs | C16 | Financial records; PII-redacted exports | P2 |
| A6 | Case category management | CRUD divisions/categories/subcats/division-mapping/playbooks | admin.super | Category tree editor (drag divisions, add subcats, link playbooks) | Category CRUD (§10.2), cache invalidation, audit | `GET/POST/PUT /admin/categories`, `PUT /admin/categories/{id}/divisions` | case_divisions, case_categories, case_category_divisions, case_subcategories, playbooks | C5 | Changes affect new cases only (historical integrity) | P1 |
| A7 | Court management | CRUD courts, levels, benches, bulk import | admin.super | Court registry (tree by level/state), import wizard, bench editor | Court CRUD (§11.2), CSV import (validated), audit | `GET/POST/PUT /admin/courts`, `POST /admin/courts/import` | courts, court_levels, court_bench_types, court_locations | C6 | Import validation (level/branch consistency) | P1 |
| A8 | Location management | Gazetteer maintenance (states→localities), geocoding fixes | admin.super, admin.ops | Gazetteer browser (hierarchical), locality add/fix, pin corrections | Gazetteer CRUD, re-geocode jobs | `GET/POST/PUT /admin/gazetteer/*` | states, districts, cities, localities | L6, C14 | Bad pins degrade search quality — monitored | P2 |
| A9 | Recommendation management | Weights, A/B, placement audit, suppression | admin.super | Weights editor (versioned), experiment setup, lawyer appearance audit, suppression list | Weight versioning (§13.6), A/B split config, suppression (time-boxed) | `PUT /admin/recommendation/weights`, `GET /admin/recommendation/appearances?lawyer=`, `POST /admin/recommendation/suppress` | system_settings, lawyer_recommendations, audit_logs | C14 | Every weight change versioned + audited | P3 |
| A10 | Reports & analytics | Platform KPIs, revenue, funnel, AI cost | admin.super, admin.finance | Overview dashboard (registrations, cases by category, premium revenue, enquiry conversion, AI cost, latency) | Scheduled materializations (`analytics_snapshots`), ad-hoc queries on replica [E] | `GET /admin/analytics/overview`, `GET /admin/analytics/revenue` | analytics_snapshots, payments, usage_ledger, ai_calls | A5 | Aggregates only (no row-level PII on dashboards) | P2 |
| A11 | Complaints & support | Tickets, complaints against lawyers, escalations | admin.support, admin.super | Ticket queue, complaint detail (linked lawyer/case), resolution workflow | Ticket CRUD, complaint → lawyer suspension linkage | `GET /admin/tickets`, `POST /admin/tickets/{id}/resolve`, `POST /admin/complaints` | support_tickets, audit_logs | A2 | Complaints against lawyers trigger review SLA | P2 |
| A12 | Audit logs | Searchable audit trail | admin.super | Audit explorer (filter by actor/action/target/case, export) | Read-only audit queries (replica), CSV export (audited) | `GET /admin/audit?actor=&action=&range=` | audit_logs | All | Export itself is audited; append-only table | P2 |
| A13 | Platform settings | Feature flags, terms version, model profiles, maintenance | admin.super | Settings panels (flags, terms version bump, model profile mapping, maintenance banner) | `system_settings` CRUD (typed validators), terms versioning flow | `GET/PUT /admin/settings/{key}` | system_settings, user_consents (version linkage) | All | Terms bump triggers re-consent flow (§22.6) | P1 |

**Admin module count: 13** (matches the Master Request list 1:1).

---

## 19. Frontend Architecture

### 19.1 Apps

| App | Audience | Bundle | Notes |
|-----|----------|--------|-------|
| `apps/web` | Citizens + lawyers | One React SPA, role-gated routes (`/` citizen, `/lawyer` lawyer portal) | Shared component library; role determined by session; lawyer routes invisible to citizens (and vice versa) |
| `apps/admin` | Admin team | Separate React SPA | Separate build, stricter CSP, IP-restricted route, MFA at login; different visual theme (density over warmth) |
| `apps/marketing` | Public | Static (Vite prerender) | Landing pages, SEO, "how it works", lawyer "become a partner" entry; links into the SPA |

### 19.2 `apps/web` structure

```
apps/web/
├── index.html
├── vite.config.ts
├── public/                    # logos, static assets
└── src/
    ├── main.tsx              # entry, router, providers
    ├── app/
    │   ├── router.tsx        # route tree + guards (auth, role, consent)
    │   ├── providers/        # QueryClient, i18n, theme, toast
    │   └── routes/
    │       ├── public/       # landing, pricing, find-a-lawyer (public part)
    │       ├── citizen/      # dashboard, cases/**, documents, chat, lawyers,
    │       │                 # payments, notifications, settings, privacy
    │       └── lawyer/       # dashboard, profile, verification, premium,
    │                         # enquiries, locations, visibility
    ├── features/             # feature slices (co-located: ui + hooks + api)
    │   ├── auth/  cases/  categories/  courts/  drive/  documents/
    │   ├── ai/    chat/    timeline/   progress/ lawyers/  payments/
    │   ├── notifications/  settings/   privacy/
    ├── components/           # shared UI (buttons, cards, modals, tables,
    │   │                     # badges: Premium / Bar-verified / AI-disclaimer)
    │   └── (shadcn/ui base)
    ├── lib/
    │   ├── api/              # generated OpenAPI client (fetch-based)
    │   ├── sse.ts            # SSE helper (chat streaming, job progress)
    │   ├── i18n/             # ta / en / hi / fr resources
    │   └── utils/
    └── styles/
```

**Conventions:** feature slices own their TanStack Query hooks; `components/` is the only cross-feature import surface; the generated API client is committed (rebuildable from the backend's OpenAPI); route guards encode the consent gates (e.g., the upload screen redirects to the terms screen if `ai_processing` consent is missing).

### 19.3 Admin app structure

Same toolchain; `features/` mirrors the 13 admin modules (A1–A13); a shared `AuditBanner` component shows "you are acting as admin — this action is recorded" on every mutating screen; MFA challenge screen at login; session TTL 12 h (vs 30 d citizen).

### 19.4 Key screen designs (what each looks like)

**Citizen dashboard:** greeting + "continue where you left off" card (latest case, progress ring, next action button); case grid (cards: case number, title, category chip, status pill, progress %, court + next hearing if set, alert badges for missing docs/deadlines); right rail: notifications, "find a lawyer" shortcut, privacy status (consents current ✓). Mobile-first: single column, bottom nav (Home, Cases, Chat, Lawyers, More).

**Case screen (tabbed):** Overview (status, court, participants, progress) · Documents (grid by slot folder, upload dropzone, per-doc status chips) · AI Assistant (chat, citations inline as doc+page chips, disclaimer footer) · Timeline (vertical narrative, verify buttons) · Reports (tier preview, purchase, download) · Court (assignments, hearings, bench) · Settings (consents, deletion).

**Find-a-lawyer:** location input (autocomplete over gazetteer) + area chips; **Section 1 "Premium partners"** (cards with "Premium" ribbon, bar-verified badge, nearest office + distance, primary areas, "Connect" CTA); **Section 2 "Recommended near you"** (same card anatomy, no ribbon, distance-sorted); honest empty states; a one-line explainer ("Premium = paid placement, not a quality rating").

**Lawyer dashboard:** status strip (verified ✓, Premium active until …, visible ✓); enquiry inbox (unread count, newest first, respond/decline); profile health (completeness score with missing-item checklist); locations map; premium management.

**Admin overview:** KPI cards (users, active cases, premium lawyers, MTD revenue, AI cost, p95 latency); queues (verification, tickets, expiring premiums); audit activity feed; category/court health (counts, last-changed).

### 19.5 UX requirements (product-level)

- **Language:** English + Tamil at launch (i18next; all strings externalized); French/Hindi content-ready.
- **Trust cues:** every AI output carries the disclaimer; every fact shows its source chip; verification badges are factual; Premium is labeled as placement.
- **Accessibility:** WCAG 2.1 AA target; keyboard navigation; contrast-safe palette; large tap targets (mobile-first, Indian mid-range phones).
- **Performance:** LCP < 2.5 s on 4G; route-level code splitting; skeletons over spinners; optimistic UI for reads.
- **Tone:** plain-language legal (no jargon walls); the "First 10 Minutes" screens are calm, step-by-step, reassuring (accident/medical context).

---

## 20. Backend Architecture

### 20.1 Service layout (one deployable, modular)

```
apps/api/
└── app/
    ├── main.py               # FastAPI factory, middleware, router mounting
    ├── core/
    │   ├── config.py         # pydantic-settings (env-driven)
    │   ├── security.py       # session auth, RBAC deps, consent deps
    │   ├── errors.py         # exception → error-envelope mapping
    │   ├── rate_limit.py     # Redis sliding-window limiter
    │   ├── audit.py          # audit writer (append-only)
    │   └── log_redact.py     # log redaction middleware
    ├── db/
    │   ├── base.py           # engine, session factory, Base
    │   ├── models/           # SQLAlchemy models (one file per domain, §8)
    │   └── alembic/          # migrations
    ├── modules/              # ← the module boundary (import-lint enforced)
    │   ├── auth/             # routers/, services/, schemas/
    │   ├── users/
    │   ├── cases/
    │   ├── categories/
    │   ├── courts/
    │   ├── drive/            # DriveClient wrapper, OAuth, sync
    │   ├── documents/
    │   ├── ai/               # task catalog, ModelProvider, citation gate
    │   ├── conversations/
    │   ├── lawyers/
    │   ├── recommendations/  # gazetteer resolution, geo query, scoring
    │   ├── payments/         # PaymentProvider (Razorpay), webhooks
    │   ├── subscriptions/
    │   ├── notifications/
    │   └── admin/
    ├── workers/
    │   ├── celery_app.py     # queues, retry policies
    │   ├── tasks_extract.py  # download, extract, OCR
    │   ├── tasks_ai.py       # classification, facts, summaries, chat
    │   ├── tasks_sync.py     # drive sync, folder bootstrap
    │   ├── tasks_reports.py  # PDF rendering
    │   └── tasks_ops.py      # reaper, expiry sweeps, backups, audits
    └── tests/                # (mirrors modules/)
```

**Module rules:** a module may import `core`, `db`, and *interfaces* of other modules (defined in each module's `contracts.py`); it may not import another module's `services/` or `models/` directly. Cross-module needs (e.g., cases→drive) go through the interface. This is what keeps the monolith modular and the firm division (§24) a segment, not a rewrite.

### 20.2 Request lifecycle

```
HTTP → [TLS/WAF] → [rate limit (Redis)] → [session auth (Redis→MySQL)]
     → [RBAC check] → [consent check (where required)]
     → [router → service] → [repository (parameterized SQL)] → [response envelope]
     → [audit write (privileged actions)] → [structured log (metadata only)]
```

**Response envelope (all endpoints):**
```json
{ "data": { … }, "meta": { "request_id": "req_01J…", "page": 1, "next_cursor": null },
  "error": null }
```
Errors: `{"data": null, "error": {"code": "drive.connection_revoked", "message": "…", "details": {}, "retry_after_s": 30}}` — stable machine codes (§21.8).

### 20.3 Authentication & authorization internals

- **Session:** cookie `nl_session` (HttpOnly, Secure, SameSite=Lax, Path=/); value = random 256-bit id; server-side record in `user_sessions` (Redis cache). Sliding expiry; admin sessions 12 h.
- **RBAC:** `require_role('admin.super')` dependency checks effective roles (primary + grants); lawyer/citizen routes check `users.role`; admin routes additionally require `mfa_enabled=1` and a fresh MFA assertion for sensitive actions (suspension, refund, settings) — step-up auth.
- **Consent:** `require_consent('ai_processing')` dependency; checked at the API edge **and** re-checked in workers (defense in depth — a job must not run on withdrawn consent even if the API was slow to notice).
- **Object-level:** every case-scoped repository method takes `case_id` + `owner_user_id` and asserts ownership (or an explicit grant row) before touching rows — the single most-tested invariant (§27.3).

### 20.4 External integrations (interface boundaries)

| Interface | Implementations | Swappable because |
|-----------|-----------------|-------------------|
| `DriveClient` | Google Drive v3 (google-api-python-client) | quota/scoping changes, or (firm stage) S3/B2 adapter (§24) |
| `ModelProvider` | OpenAI-compatible chat (licensed endpoint / commercial API / self-hosted) | O-1; firm-stage private endpoint (§24) |
| `OcrProvider` | PaddleOCR (local) → Tesseract (fallback) → commercial API (last resort) | Tamil accuracy benchmarks |
| `SttProvider` | commercial STT (or local whisper-class [O]) | cost/quality |
| `PaymentProvider` | Razorpay → (Stripe for FR [E]) | market |
| `NotifyProvider` | email (SES-class) → SMS/WhatsApp [O] | O-10 |
| `TempStore` | tmpfs (processing) + expiring object bucket (report PDFs) | firm-stage firm-owned storage (§24) |

### 20.5 Background jobs & reliability

- **Queues:** `extract` (CPU-heavy OCR), `ai` (model calls), `sync` (Drive), `default` (reports, ops). Worker pools sized per queue (extract: 2–4; ai: 2–4; sync: 1–2; default: 1).
- **Idempotency:** every job carries `job_key` (unique in `ai_jobs`); re-delivery is a no-op if the key is already terminal-success.
- **Retry:** exponential backoff + jitter (base 30 s, ×2, max 5); retryable error classes only (transient Drive/model errors); permanent errors (consent withdrawn, file gone) → `failed` + user-facing state.
- **Reaper (beat, 5 min):** `running` jobs older than 2× median duration → `failed` → auto-requeue (once); orphan tmpfs dirs burned.
- **Progress:** workers publish progress to Redis (`sse:job:{id}`); the API's SSE endpoint tails it; the UI shows honest percentages.
- **Beat singletons:** Redis lock (`lock:beat`) prevents duplicate scheduled runs if two beats ever run.

### 20.6 Observability

- **Structured JSON logs** (one line per event; fields: ts, level, request_id, user_id (hashed in logs), module, action, duration_ms, outcome) — **no document content, no raw PII** (redaction middleware + lint).
- **Metrics (Prometheus):** request rate/latency/error by route; queue depths; job durations by task; model latency/cost; Drive API error rates; session counts; DB pool saturation.
- **Tracing:** request_id propagated API→worker→external calls (header + job arg); OpenTelemetry [O] if the team wants full traces.
- **Alerting:** error-rate spikes, queue backlog > threshold, model cost anomaly (§14.11), Drive quota > 80 %, backup failure, restore-drill failure, consent-sweep anomalies.
- **Health:** `/healthz` (liveness), `/readyz` (DB + Redis + Drive token cache + model endpoint ping), `/versionz` (schema version, build sha).

---

## 21. API Specifications

Base: `https://api.<domain>/api/v1`. JSON everywhere (`application/json`), except multipart-free direct uploads (Drive handles bytes) and SSE streams. All times ISO-8601 UTC in payloads; the frontend renders in Asia/Calcutta.

### 21.0 Conventions (apply to every endpoint)

| Concern | Rule |
|---------|------|
| Versioning | `/api/v1` prefix; breaking changes → `/api/v2` with overlap window; non-breaking additions are additive (new optional fields, new endpoints) |
| Auth | Cookie session (`nl_session`) for user flows; `Authorization: Bearer <service_token>` for webhooks (Razorpay) and internal job triggers; admin routes additionally require MFA step-up for mutations |
| Idempotency | `Idempotency-Key` header honored on all `POST`s that create resources (case, document-import, payment-intent, enquiry, job). Server stores key→result for 24 h (Redis); replay returns the original result |
| Pagination | Cursor-based: `?cursor=<opaque>&limit=50` (max 100); response `meta.next_cursor`; lists never use OFFSET |
| Rate limiting | Sliding window in Redis per (route-class, user/IP): auth 10/min/IP+email; general 300/min/user; AI chat 20/min/user; uploads 20/hour/user; admin 600/min. `429` + `Retry-After` |
| Errors | Stable machine codes, §21.8; envelope `{data, meta, error}` |
| Logging | request_id on every response header (`X-Request-Id`); metadata-only logs |
| CORS | Same-origin only (SPA served from same domain); no cross-origin browser access to the API |

### 21.1 Group: Auth (C1)

| Method & path | Purpose | Auth | Request (key fields) | Response (key fields) | MySQL interactions |
|---|---|---|---|---|---|
| `POST /auth/register` | Create account | none | `{email, password, language, role: citizen\|lawyer, terms_version_accepted, consents:[…]}` | `{user_id, email_verified:false, verification_sent_at}` | INSERT users, user_profiles, user_consents, email_verifications; audit |
| `POST /auth/login` | Login | none | `{email, password}` | `{session_cookie, user:{id, role, email_verified}}` | SELECT users (hash check), INSERT user_sessions |
| `POST /auth/logout` | Kill session | user | — | `{ok}` | DELETE user_sessions row; Redis evict |
| `POST /auth/verify-email` | Confirm email | none | `{token}` | `{ok}` | UPDATE users.email_verified_at; DELETE email_verifications |
| `POST /auth/password-reset` | Request reset link | none (rate-limited) | `{email}` | `{sent:true}` (always, no oracle) | INSERT email_verifications (kind=reset) |
| `POST /auth/password-reset/confirm` | Set new password | none | `{token, new_password}` | `{ok}` | UPDATE users.password_hash; DELETE all user_sessions for user |
| `POST /auth/change-password` | Change password | user | `{current_password, new_password}` | `{ok}` | as above |

**Example — register:**
```json
POST /api/v1/auth/register
{
  "email": "priya@example.com",
  "password": "••••••••",
  "language": "ta",
  "role": "citizen",
  "terms_version_accepted": "2026-12-01",
  "consents": [
    {"purpose": "account_and_data", "granted": true},
    {"purpose": "ai_processing", "granted": true},
    {"purpose": "lawyer_contact", "granted": false}
  ]
}
→ 201 {"data":{"user_id":"USR-000123","email_verified":false,"verification_sent_at":"2026-12-30T03:22:11Z"},"meta":{"request_id":"req_01J…"},"error":null}
```

### 21.2 Group: User (C2, C18, C19)

| Method & path | Purpose | Auth | Request | Response | MySQL |
|---|---|---|---|---|---|
| `GET /users/me` | Own profile | user | — | `{user, profile, consents:[…]}` | SELECT users, user_profiles, user_consents |
| `PUT /users/me/profile` | Edit profile | user | `{display_name, phone?, language, home_state_id?, home_city_id?, home_locality_id?}` | `{profile}` | UPDATE user_profiles |
| `GET /users/me/sessions` | List active sessions | user | — | `[{id, device_hint, ip_range, created_at, last_seen_at, current}]` | SELECT user_sessions |
| `DELETE /users/me/sessions/{id}` | Kill one session | user | — | `{ok}` | DELETE row |
| `POST /users/me/sessions/logout-all` | Kill all | user | — | `{ok}` | DELETE all rows; Redis flush |
| `GET /consents` | Consent ledger | user | — | `[{purpose, granted, version, granted_at, withdrawn_at, audit_ref}]` | SELECT user_consents |
| `POST /consents/{purpose}/withdraw` | Withdraw consent | user | `{reason?}` | `{ok, effect:"ai_processing jobs for your cases will stop"}` | INSERT new user_consents row (append-only); audit; enqueue consent-sweep job |
| `POST /privacy/export` | Data export | user | — | `{export_job_id, eta}` | INSERT ai_jobs(task=privacy_export); job writes JSON to temp store, signed URL |
| `POST /privacy/delete-account` | Request deletion | user | `{confirmation:"DELETE MY ACCOUNT"}` | `{deletion_request_id, grace_days:14}` | INSERT deletion_requests; audit |

**Example — withdraw consent:**
```json
POST /api/v1/consents/ai_processing/withdraw
{"reason": "changed my mind"}
→ 200 {"data":{"ok":true,"effect":"AI processing and chat for your cases will stop. Your documents stay in your Drive untouched."},"error":null}
```

### 21.3 Group: Case (C4, C7, C12, C13)

| Method & path | Purpose | Auth | Request | Response | MySQL |
|---|---|---|---|---|---|
| `GET /cases` | My cases | user | `?cursor=&limit=&status=` | `[{case_number, title, category, division, status, progress_pct, next_action, updated_at}]` | SELECT cases JOIN case_categories (owner predicate) |
| `POST /cases` | Create case (consent-gated) | user | see example below | `{case_number, id, status:"created", folder_bootstrap:"queued"}` | TXN: allocate `case_number_sequences`, INSERT cases, case_events, case_playbook_state; audit; enqueue folder-bootstrap job (§32.5) |
| `GET /cases/{id}` | Case detail | owner | — | `{case, category, court, participants, progress, consents_snapshot}` | SELECT across case domain (owner predicate) |
| `PATCH /cases/{id}` | Edit title/participants | owner | `{title?, participants?}` | `{case}` | UPDATE cases; INSERT case_participants; audit |
| `GET /cases/{id}/overview` | Dashboard aggregation | owner | — | `{progress, missing_docs, deadlines, recent_events, notifications_count}` | aggregated SELECTs |
| `GET /cases/{id}/timeline` | Timeline | owner | `?cursor=` | `[{date, kind, text, source_doc?, verified_by?}]` | SELECT case_timelines, case_events, facts |
| `POST /cases/{id}/timeline` | Manual timeline entry | owner | `{date, text, kind}` | `{entry}` | INSERT case_timelines (kind=manual) |
| `POST /timeline/{id}/verify` | Verify a curated entry | owner | — | `{entry, verified_by:me}` | UPDATE case_timelines.verified_by |
| `GET /cases/{id}/progress` | Playbook progress | owner | — | `{steps:[{code, label, status, hint}], missing_docs:[…]}` | SELECT case_playbook_state, missing_doc_register, playbook_steps |
| `POST /missing-docs/{id}/resolve` | Mark missing doc handled | owner | `{resolution:"uploaded"\|"not_applicable", note?}` | `{item}` | UPDATE missing_doc_register |
| `DELETE /cases/{id}` | Delete case | owner | — | `{ok, drive_cleanup:"queued"}` | TXN: soft-delete cases; cascade derived data; enqueue Drive cleanup job (authorized folders only) |

**Example — create case:**
```json
POST /api/v1/cases
{
  "title": "Motor accident claim – Chennai",
  "division_code": "civil",
  "category_code": "motor_accident",
  "subcategory_code": "third_party_claim",
  "court": {"court_id": 4821, "bench_type_id": null},
  "opposite_party": {"name": "Chennai MTC Ltd", "type": "company"},
  "incident_date": "2026-12-14",
  "summary": "Hit by a bus near T. Nagar; hospitalised 3 days; seeking compensation."
}
→ 201 {"data":{"case_number":"91-TN-CIV-261230-0001-MOTOR-ACCIDENT","id":123,"status":"created","folder_bootstrap":"queued","consents_snapshot":["account_and_data","ai_processing"]},"error":null}
```
Validation: consent `ai_processing` must be active (else `409 consent.required`); category must map to the chosen division (else `422 category_division_mismatch`); court level must be consistent with category's typical forum (warning, not block). **The case number is generated server-side inside the creation transaction per §32** — the client never supplies it; the response exposes it as `case_number`.

### 21.4 Group: Category (C5)

| Method & path | Purpose | Auth | Request | Response | MySQL |
|---|---|---|---|---|---|
| `GET /categories` | Full tree (public read) | none | `?division=civil` | `[{division, categories:[{code,name,description,subcategories:[…]}]}]` | SELECT case_divisions, case_categories, case_category_divisions, case_subcategories (Redis-cached 5 min) |
| `GET /categories/{code}` | One category detail | none | — | `{category, divisions, subcategories, playbook_hint}` | same |

### 21.5 Group: Drive (C3)

| Method & path | Purpose | Auth | Request | Response | MySQL |
|---|---|---|---|---|---|
| `POST /drive/connect` | Start OAuth | user | `{scope_level:"drive.file"\|"drive.readonly"}` | `{authorize_url, pending_connection_id}` | INSERT drive_connections(status=pending) |
| `GET /drive/callback` | OAuth redirect | none (state-verified) | `?code&state` | 302 → app | code exchange; encrypt tokens; UPDATE drive_connections(status=active); enqueue root-folder bootstrap |
| `GET /drive/accounts` | Connected accounts | user | — | `[{connection_id, account_email, scope_level, status, root_folder_ready}]` | SELECT drive_connections |
| `POST /drive/{conn}/disconnect` | Disconnect | owner | — | `{ok, tokens_destroyed:true}` | UPDATE status=revoked; destroy encrypted tokens; audit |
| `POST /drive/{conn}/resync` | Force sync sweep | owner | — | `{sync_job_id}` | enqueue sync job |
| `GET /drive/{conn}/sync-status` | Sync state | owner | — | `{last_sync_at, files_scanned, files_added, status}` | SELECT drive_sync_logs |

### 21.6 Group: Document (C8)

| Method & path | Purpose | Auth | Request | Response | MySQL |
|---|---|---|---|---|---|
| `GET /cases/{id}/documents` | Doc list by slot | owner | `?slot=10_Original` | `[{id, name, size_bytes, mime, slot, status, version, uploaded_at, analysis_status}]` | SELECT drive_documents, document_versions |
| `POST /cases/{id}/documents/upload-credential` | Get direct-upload credential | owner | `{slot_code, filename, size_bytes, mime}` | `{upload_url, drive_folder_id, expires_in:900, constraints:{max_size_mb:100}}` | validate slot/quota; mint folder-scoped upload token (temp store) |
| `POST /documents/{id}/import-complete` | Confirm upload landed | owner | `{drive_file_id, checksum_sha256}` | `{document_id, version, processing:"queued"}` | TXN: INSERT drive_documents + document_versions; enqueue extract job; audit |
| `POST /documents/{id}/replace` | Replace with new version | owner | `{drive_file_id}` | `{version:n+1, processing:"queued"}` | INSERT document_versions; old version kept; reprocess |
| `DELETE /documents/{id}` | Delete (Drive trash + rows) | owner | — | `{ok, drive_trashed:true}` | soft-delete rows; Drive trash call; audit |
| `GET /documents/{id}` | Doc detail | owner | — | `{doc, versions:[…], analysis, extraction}` | SELECT across doc domain |

**Example — import-complete:**
```json
POST /api/v1/documents/456/import-complete
{"drive_file_id":"1AbC…xyz","checksum_sha256":"9f2c…"}
→ 201 {"data":{"document_id":456,"version":1,"processing":"queued","estimated_minutes":4},"error":null}
```

### 21.7 Group: AI (C9, C10)

| Method & path | Purpose | Auth | Request | Response | MySQL |
|---|---|---|---|---|---|
| `GET /documents/{id}/analysis` | Per-doc analysis | owner | — | `{doc_type, confidence, key_points:[{text, citation:{doc,page}}], risks:[…], needs_review, disclaimer}` | SELECT document_analysis, extracted_metadata, extraction_runs |
| `POST /documents/{id}/review` | Resolve needs_review | owner | `{decision:"confirmed"\|"corrected", corrections?}` | `{ok}` | UPDATE document_analysis.needs_review=false; audit |
| `GET /cases/{id}/summaries` | Summaries | owner | `?topic=` | `[{id, topic, version, status, accepted_at, generated_at}]` | SELECT ai_summaries |
| `GET /summaries/{id}` | Summary body | owner | — | `{text, citations:[{fact_id, doc, page}], disclaimer}` | SELECT ai_summaries + citation join |
| `POST /cases/{id}/summaries/regenerate` | Regenerate | owner | `{topic?, force?}` | `{job_id}` | INSERT ai_jobs; consent re-check |
| `POST /summaries/{id}/accept` | Accept version | owner | — | `{ok}` | UPDATE ai_summaries.status=accepted; supersede prior |
| `GET /jobs/{id}` | Job status | owner | — | `{task, status, progress_pct, error?}` | SELECT ai_jobs (Redis mirror for liveness) |
| `GET /jobs/stream` | SSE progress stream | owner | `?ids=j1,j2` | SSE events `{job_id, progress_pct, status}` | Redis pub/sub tail |

### 21.8 Group: Conversation (C11)

| Method & path | Purpose | Auth | Request | Response | MySQL |
|---|---|---|---|---|---|
| `GET /cases/{id}/conversations` | Threads | owner | `?since=&cursor=` | `[{id, started_at, last_message_at, rolling_summary_excerpt}]` | SELECT conversation_sessions |
| `POST /cases/{id}/conversations` | New thread | owner | `{topic?}` | `{conversation_id}` | INSERT conversation_sessions |
| `GET /conversations/{id}` | Messages | owner | `?cursor=` | `[{id, role, text, citations:[{doc,page,fact_id}], created_at, feedback?}]` | SELECT conversation_messages |
| `POST /conversations/{id}/messages` | Send message (streams) | owner | `{text}` | SSE: token deltas → final `{message_id, citations, disclaimer}` | INSERT conversation_messages (final); INSERT ai_calls (cost, latency); rolling-summary job |
| `POST /messages/{id}/feedback` | Thumbs up/down | owner | `{rating, note?}` | `{ok}` | UPDATE conversation_messages.feedback |

**Example — chat message (SSE):**
```
POST /api/v1/conversations/78/messages
{"text": "What did we discuss yesterday about the hospital bills?"}
→ 200 text/event-stream
event: delta  data: {"t":"Based on the invoice you uploaded on 28 Dec…"}
event: delta  data: {"t":" (invoice_2026-12-28.pdf, p.2)…"}
event: done   data: {"message_id":9012,"citations":[{"doc":"invoice_2026-12-28.pdf","page":2,"fact_id":551}],"disclaimer":"AI-generated; verify against originals."}
```
Note: "what did we discuss yesterday" is answered from `conversation_messages` + rolling summaries by date range — **no reprocessing of documents** (§15.3).

### 21.9 Error code catalogue (excerpt)

| Code | HTTP | Meaning | Client behavior |
|------|------|---------|-----------------|
| `validation.failed` | 422 | Field-level errors in `error.details` | Show field errors |
| `auth.session_expired` | 401 | Session dead | Redirect to login, preserve state |
| `auth.mfa_required` | 403 | Admin step-up needed | Show MFA challenge |
| `consent.required` | 409 | Missing/withdrawn consent | Route to consent screen |
| `consent.withdrawn_mid_job` | 409 | Consent withdrawn during processing | Explain, offer re-consent |
| `case.not_owner` | 404 | Ownership failed (deliberately 404, not 403) | Show generic not-found |
| `drive.connection_revoked` | 409 | Google revoked access | Show reconnect banner |
| `drive.quota_exceeded` | 429 | Daily quota hit | Retry later (backoff) |
| `drive.permission_denied` | 403 | File outside authorized folder | Explain scope |
| `document.too_large` | 413 | >100 MB | Suggest splitting |
| `document.unsupported_type` | 415 | Unknown MIME | List supported types |
| `ai.model_unavailable` | 503 | Model endpoint down | Retry with backoff; job auto-retries |
| `ai.low_confidence` | 200 (flag) | Result flagged `needs_review` | Show review UI |
| `payment.gateway_declined` | 402 | Gateway refused | Show reason, retry |
| `payment.already_paid` | 409 | Idempotent replay | Treat as success |
| `rate_limited` | 429 | Window exceeded | Honor `Retry-After` |
| `internal.error` | 500 | Unexpected | Log; user sees generic message + request_id |

### 21.10 Group: Lawyer (L1–L12)

| Method & path | Purpose | Auth | Request | Response | MySQL |
|---|---|---|---|---|---|
| `POST /auth/register?role=lawyer` | Lawyer signup | none | as citizen + `{bar_state, bar_number, years_experience}` | `{user_id, lawyer_id, onboarding_checklist:[…]}` | INSERT users, lawyers, lawyer_profiles |
| `GET /lawyers/me/dashboard` | Lawyer home | lawyer | — | `{badges, premium:{status,expires_at}, enquiries:{unread,total_today}, profile_score}` | aggregated SELECTs |
| `GET/PUT /lawyers/me/profile` | Profile | lawyer | `{bio, photo_drive_id?, languages[], courts_served[], availability_note}` | `{profile, completeness_score}` | UPDATE lawyer_profiles |
| `POST /lawyers/me/verification` | Submit bar proof | lawyer | `{bar_certificate_drive_id, additional_notes?}` | `{verification_id, status:"submitted"}` | INSERT lawyer_verification; notify admin queue |
| `GET /lawyers/me/verification` | Status | lawyer | — | `{status, submitted_at, decision?, reason?}` | SELECT lawyer_verification |
| `POST/PUT/DELETE /lawyers/me/qualifications` | Qualifications | lawyer | `{degree, institution, year, certificate_drive_id?}` | `{qualification}` | CRUD lawyer_qualifications |
| `PUT /lawyers/me/practice-areas` | Areas | lawyer | `{area_ids:[…], primary_area_id}` (≤10) | `{practice_areas}` | REPLACE lawyer_practice_areas |
| `POST/PUT/DELETE /lawyers/me/locations` | Offices | lawyer | `{label, address, state_id, district_id, city_id, locality_id?, lat, lng, search_radius_km}` | `{location, geocoded:true}` | CRUD lawyer_locations (+ gazetteer pin) |
| `GET /lawyers/me/enquiries` | Inbox | lawyer | `?status=&cursor=` | `[{id, citizen_ref, area, excerpt, consent_ref, created_at, status}]` | SELECT lawyer_enquiries (owner predicate) |
| `POST /enquiries/{id}/respond` | Respond | lawyer | `{message}` | `{ok, citizen_notified:true}` | UPDATE status=responded; INSERT notification to citizen |
| `POST /enquiries/{id}/decline` | Decline | lawyer | `{reason?}` | `{ok}` | UPDATE status=declined |
| `PUT /lawyers/me/visibility` | Toggles | lawyer | `{is_visible?, accept_enquiries?}` | `{lawyer}` | UPDATE lawyers |

### 21.11 Group: Recommendation / Discovery (C14, C15)

| Method & path | Purpose | Auth | Request | Response | MySQL |
|---|---|---|---|---|---|
| `GET /lawyers/search` | Two-section search | none (or user) | `?loc="T. Nagar, Chennai"&area=motor_accident&radius_km=25&cursor=` | see example | gazetteer resolve → geo query (SPATIAL) → score (§13.4) → split premium/recommended → cache 5 min |
| `GET /lawyers/{id}` | Public profile | none | — | `{name, photo, badges, areas, locations:[{address, distance_km}], qualifications_public, premium_label, disclaimer}` | SELECT lawyer domain (public fields only) |
| `POST /lawyers/{id}/enquiries` | Connect (consent-gated) | user | `{message, consent:"lawyer_contact"}` | `{enquiry_id, status:"sent"}` | consent check → INSERT lawyer_enquiries (consent_ref), user_consents; notify lawyer; log recommendation event |
| `GET /locations/suggest` | Location autocomplete | none | `?q="chenn"` | `[{name, type, state, lat, lng}]` | gazetteer LIKE + ST_DistanceSphere rank |

**Example — lawyer search:**
```json
GET /api/v1/lawyers/search?loc=T.%20Nagar,%20Chennai&area=motor_accident&radius_km=25
→ 200 {
  "data": {
    "premium": [
      {"id":"LAW-00031","name":"Adv. R. Kumar","premium_label":true,"bar_verified":true,
       "nearest_office":{"address":"12 Anna Salai","distance_km":1.2},"primary_areas":["Motor Accident","Insurance"],
       "years":14,"profile_score":0.92}
    ],
    "recommended": [
      {"id":"LAW-00042","name":"Adv. S. Meena","premium_label":false,"bar_verified":true,
       "nearest_office":{"address":"45 Usman Road","distance_km":2.8},"primary_areas":["Motor Accident"],
       "years":9,"profile_score":0.81}
    ]
  },
  "meta": {"request_id":"req_01J…","cache_hit":true,"scored_candidates":37}
}
```
Every impression is appended to `lawyer_recommendations` (position, score, weights_version) — the placement-audit trail (§13.6).

### 21.12 Group: Court (C6)

| Method & path | Purpose | Auth | Request | Response | MySQL |
|---|---|---|---|---|---|
| `GET /courts` | Registry browse | none | `?level=high_court&state=tamil_nadu` | `[{id, name, level, branch, city, benches:[…]}]` | SELECT courts JOIN court_levels (cached) |
| `GET /courts/{id}` | Court detail | none | — | `{court, location, benches, parent_court_id}` | SELECT courts, court_locations, court_bench_types |
| `PUT /cases/{id}/court` | Assign court | owner | `{court_id, bench_type_id?}` | `{assignment}` | INSERT/UPDATE case_court_assignments; validate bench applicability |

### 21.13 Group: Payment (C16, L7)

| Method & path | Purpose | Auth | Request | Response | MySQL |
|---|---|---|---|---|---|
| `POST /payments/intent` | Create order | user | `{product:"report_tier_m"\|"senior_review"\|"lawyer_premium", case_id?}` | `{order_id, amount, currency, razorpay_order_id, key_id}` | INSERT payments(status=created); audit |
| `POST /payments/webhook` | Gateway webhook | service token | Razorpay payload (signature-verified) | `{received:true}` | TXN: UPDATE payments(status=paid); INSERT invoices; grant entitlement (report unlock / premium activation) — idempotent on `razorpay_payment_id` |
| `GET /payments` | My payments | user | `?cursor=` | `[{id, product, amount, status, paid_at, invoice_id}]` | SELECT payments, invoices |
| `GET /invoices/{id}` | Invoice | user | — | `{invoice, download_url?}` | SELECT invoices |
| `GET /pricing` | Public price list | none | `?market=in` | `{tiers:[{code,size_range,price}], senior_review_price}` | SELECT pricing_plans (cached) |

**Example — payment intent:**
```json
POST /api/v1/payments/intent
{"product":"report_tier_m","case_id":123}
→ 201 {"data":{"order_id":"PAY-000771","amount":1999,"currency":"INR","razorpay_order_id":"order_Nx9…","key_id":"rzp_live_…","expires_in":900},"error":null}
```
Webhook handling: verify HMAC signature → parse `razorpay_payment_id` → if `payments.status != 'paid'` run the grant TXN, else no-op (idempotent). Entitlement grants are the **only** path that unlocks reports or activates premium — never the client.

### 21.14 Group: Subscription (L8)

| Method & path | Purpose | Auth | Request | Response | MySQL |
|---|---|---|---|---|---|
| `GET /lawyers/me/premium` | Status | lawyer | — | `{status, plan, activated_at, expires_at, auto_renew, invoices:[…]}` | SELECT lawyer_subscriptions |
| `PUT /lawyers/me/premium/auto-renew` | Toggle | lawyer | `{auto_renew:bool}` | `{ok}` | UPDATE lawyer_subscriptions |
| `POST /lawyers/me/premium/renew` | Renew now | lawyer | — | `{intent}` (→ payments group) | INSERT payments(product=lawyer_premium) |

Expiry semantics (M-12, §12.4): a nightly sweep flips `active→expired` at midnight; expired lawyers **remain in Recommended** (listed, unranked-premium); refunds and suspensions remove them from **both** sections immediately.

### 21.15 Group: Notification (C17)

| Method & path | Purpose | Auth | Request | Response | MySQL |
|---|---|---|---|---|---|
| `GET /notifications` | Feed | user | `?cursor=&unread=` | `[{id, kind, title, body, deep_link, created_at, read_at}]` | SELECT notifications (owner predicate) |
| `POST /notifications/{id}/read` | Mark read | user | — | `{ok}` | UPDATE read_at |
| `POST /notifications/read-all` | Mark all | user | — | `{ok}` | UPDATE batch |

Kinds: `enquiry_received` (lawyer), `enquiry_response` (citizen), `hearing_reminder`, `premium_expiring`, `verification_decision`, `payment_receipt`, `consent_change`, `system`.

### 21.16 Group: Admin (A1–A13)

All under `/admin/*`; auth = admin session + role; mutations require MFA step-up and write `audit_logs`. Representative endpoints:

| Method & path | Purpose | Role | Request | Response | MySQL |
|---|---|---|---|---|---|
| `GET /admin/users` | Search users | ops+ | `?q=&status=&cursor=` | user list (PII-minimized) | SELECT users, user_profiles |
| `POST /admin/users/{id}/suspend` | Suspend | super | `{reason, days?}` | `{ok}` | UPDATE users.status; revoke sessions; audit |
| `GET /admin/lawyers` | Roster | ops+ | `?status=&premium=` | lawyer list | SELECT lawyers, lawyer_subscriptions |
| `POST /admin/lawyers/{id}/suspend` | Suspend lawyer | super | `{reason}` | `{ok, removed_from:"both_sections"}` | UPDATE lawyers.suspended_until; cache bust; audit |
| `GET /admin/verification-queue` | Queue | ops+ | `?cursor=` | pending submissions | SELECT lawyer_verification WHERE status=submitted |
| `POST /admin/verification/{id}/decide` | Decide | super | `{decision:"approved"\|"rejected"\|"info_requested", note}` | `{ok}` | UPDATE lawyer_verification, lawyers.bar_verified; notify; audit |
| `GET /admin/premium` | Premium roster | finance+ | `?expiring_within=7d` | list | SELECT lawyer_subscriptions |
| `POST /admin/premium/{id}/refund` | Refund | finance | `{amount, reason, gateway_ref}` | `{ok, lawyer_removed:true}` | TXN: INSERT refunds, UPDATE payments totals + subscription status=refunded; gateway refund call **after commit** with retry; audit |
| `GET/POST/PUT /admin/categories*` | Category CRUD | super | per §8.2 shapes | `{…}` | category domain; cache bust; audit |
| `GET/POST/PUT /admin/courts*` | Court CRUD | super | per §8.6 shapes | `{…}` | courts domain; audit |
| `POST /admin/courts/import` | Bulk import | super | `{csv_base64, dry_run:bool}` | `{rows, errors:[{row, field, why}]}` | validated TXN insert; audit |
| `PUT /admin/recommendation/weights` | Weights | super | `{weights:{geo:.35,…}, notes}` | `{weights_version:n+1}` | INSERT system_settings (versioned); audit |
| `GET /admin/analytics/overview` | KPIs | super+ | `?range=30d` | KPI payload | SELECT analytics_snapshots |
| `GET /admin/audit` | Audit explorer | super | `?actor=&action=&range=&cursor=` | audit rows | SELECT audit_logs (replica) |
| `GET/PUT /admin/settings/{key}` | Settings | super | typed per key | `{value}` | UPDATE system_settings; audit |

### 21.17 Background-job API surface (internal)

Jobs are triggered by service calls (enqueue), never directly by clients. Internal HTTP (service token, LAN-only) for ops:

| Endpoint | Purpose |
|---|---|
| `POST /internal/jobs/{id}/requeue` | Manually requeue a failed job (audit-logged) |
| `GET /internal/jobs?queue=ai&status=failed` | Ops triage list |
| `POST /internal/sweeps/run` | Force-run a scheduled sweep (premium expiry, consent sweep, reaper) |
| `GET /internal/health/detail` | Component health (DB pool, Redis, Drive token cache, model ping) |

### 21.18 Retry, idempotency & consistency rules (summary)

1. **Client retries** are safe on every POST via `Idempotency-Key` (24 h dedupe window).
2. **Webhooks** are idempotent on gateway payment id; out-of-order events tolerated (state machine ignores backward transitions).
3. **Worker jobs** are idempotent on `job_key`; re-delivery after crash is a no-op or a clean re-run (tmpfs is empty after crash).
4. **Cross-entity consistency** (payment→entitlement, premium→listing, consent→job-stop) always happens inside a single MySQL TXN; external side effects (gateway refund, Drive trash) are **after-commit** with retry and reconciliation — the DB is the source of truth, external state converges to it.
5. **Rate limits** are advisory for UX, mandatory for abuse: auth, AI chat, uploads, admin.
6. **Versioning**: `/api/v1` frozen at launch; additive changes only until v2 is justified; OpenAPI spec is the contract, generated client committed in `apps/web`.

---

## 22. Security & Privacy Architecture

### 22.1 Threat model (what we protect, from whom)

| Asset | Threats | Primary controls |
|-------|---------|------------------|
| Original documents (in user's Drive) | Unauthorized read; platform exfiltration | Zero-storage (§9); folder-scoped tokens; least-scope OAuth; no bulk export paths; audit |
| Derived data (text, facts, summaries in MySQL) | DB compromise; insider access; SQLi | Encryption at rest; parameterized queries only; RBAC; append-only audit; log redaction |
| AI context (sent to model) | Model-side retention; prompt injection leaking data | Minimal-context prompts (§14); no unrelated case data in one prompt; injection screening; vendor DPA where used |
| Sessions/tokens | Session hijack; CSRF; token theft | HttpOnly/Secure/SameSite cookies; CSRF state in OAuth; session revocation; IP anomaly flags [O] |
| Drive refresh tokens | DB leak → permanent Drive access | AES-256-GCM envelope encryption (§9.5); key in secrets manager, never in DB |
| Payments | Fraud, double-charge, webhook forgery | Gateway-hosted PCI scope; HMAC webhook verification; idempotent grants |
| Admin surface | Insider abuse; credential theft | MFA; step-up auth; append-only audit; separate app + IP restriction [O] |
| Availability | DDoS, misconfiguration | Cloudflare WAF; rate limiting; backups + DR (§23.8) |

### 22.2 Authentication & session security

- Passwords: **Argon2id** (memory 19 MiB, iterations 2, parallelism 1) — no MD5/SHA chains, ever.
- Session cookie: `nl_session`, HttpOnly, Secure, SameSite=Lax, Path=/; 256-bit random id; server-side record with device hint + IP range; sliding expiry 30 days (citizen), 12 h (admin).
- **Logout everywhere** revokes all sessions instantly (single UPDATE + Redis flush).
- Login throttling: 5 failures → 15-minute lock per (email, IP); progressive backoff.
- Email verification mandatory before first case creation; password reset tokens single-use, 30-min TTL.
- MFA: optional for citizens [O]; **mandatory for admin** (TOTP, A-11); step-up required for suspension/refund/settings actions.
- OAuth (Drive): authorization-code + PKCE; `state` CSRF token single-use; redirect URI allow-list; tokens exchanged server-side only.

### 22.3 Authorization (RBAC + object-level)

- Roles: `citizen`, `lawyer`, `admin.support`, `admin.ops`, `admin.finance`, `admin.super` (grants table; a user may hold multiple).
- Route guards (role) + **object-level ownership predicates** on every case/document/conversation read (the §20.3 invariant).
- Admin support access to a user's data = scoped, time-boxed, and audit-logged with reason (impersonation is a first-class audited action, not a backdoor).
- Deny-by-default: any endpoint not explicitly permitted for a role is 403; unknown case ids are 404 (no existence oracle).

### 22.4 Data minimization & handling rules

- Store the minimum: no raw document bytes (A-15); extracted text is derived data with its own retention policy (O-4: default — keep until account deletion, then purge; admin-configurable).
- PII fields (phone, DOB) are never rendered in lists, logs, or exports beyond the owner's own view.
- Logs: redaction middleware strips document content, message bodies, and PII from structured logs; only metadata (ids, durations, codes).
- AI prompts: minimal context assembly (§15.3) — only the queried case's data; no cross-case data in one prompt; no user PII beyond what the case requires.
- Third-party processors: Google (Drive), Razorpay, email provider, model endpoint (if commercial). Each has a DPA/data-flow entry in the privacy register; **Google's processing of Drive files is Google's responsibility under their ToS — we do not assume Drive transfers our DPDP duties to them** (see §22.10).

### 22.5 Encryption

| Layer | Control |
|-------|---------|
| In transit | TLS 1.2+ everywhere (Cloudflare edge → origin; origin mTLS [O]); HSTS |
| At rest (VM) | LUKS full-disk encryption on the VPS |
| At rest (DB) | InnoDB tablespace encryption (MySQL 8.4) + LUKS belt-and-braces |
| Drive tokens | AES-256-GCM envelope: data key per connection, wrapped by a master key in the secrets manager (§9.5) |
| Secrets | `.env` never in repo; secrets manager (Vault-class or cloud secret store) injected at boot; rotation procedure documented |
| Backups | Encrypted at rest (restic class) + encrypted transfer |

### 22.6 Consent management (M-13) [cross-ref §21.2, §22.10]

- **Consent ledger** (`user_consents`, append-only): every grant/withdrawal is a new row — `{user_id, purpose, granted, terms_version, granted_at, withdrawn_at, source}`. Purposes: `account_and_data`, `ai_processing`, `lawyer_contact`, `communications` [O].
- **Granularity:** consents are per-purpose, not blanket; the registration screen presents each with plain-language explanation and default state (opt-in for `ai_processing` and `lawyer_contact` — the product does not function without them; opt-out available for `communications`).
- **Withdrawal semantics:** withdrawing `ai_processing` stops new AI jobs immediately (workers re-check consent before each model call); already-generated outputs remain (they were lawfully produced) but regeneration is blocked. Withdrawing `lawyer_contact` blocks new enquiries; existing enquiries complete their lifecycle.
- **Terms versioning:** `terms_version` on every consent row; a terms update (admin A13) triggers a re-consent flow on next login — continued use after the notice = re-grant, logged.
- **Evidence:** the ledger is the audit trail for DPDP consent claims (§22.10); exportable by the user (§21.2 `POST /privacy/export`).

### 22.7 Account deletion & data lifecycle [cross-ref §21.2, §8.1.7]

- **Request:** `POST /privacy/delete-account` → `deletion_requests` row, 14-day grace (cancelable).
- **Purge (at expiry):** user row → tombstone (id kept, PII nulled); sessions killed; consents deleted; Drive connections revoked + tokens destroyed; cases cascaded (derived data purged; Drive folders/files deleted **only where the user authorized** — otherwise left in their Drive, which is their property); extracted text purged per O-4 policy.
- **Survivors (legal hold):** `payments`, `invoices`, `lawyer_enquiries` (PII-redacted), `audit_logs` — retained per tax/legal record-keeping schedules (7 years INR default [O-6]), PII fields redacted after the retention window.
- **Drive-side reality check:** we can delete *our* references and *our* derived data; files the user uploaded to their own Drive remain theirs. The deletion confirmation screen states this explicitly.
- **Lawyer deletion:** profile hidden from search; enquiries retained (redacted); tokens destroyed.

### 22.8 Document access control

- Every document read goes through the owner predicate; Drive access uses the **folder-scoped** credential, so even a compromised worker process cannot reach outside the case folder tree (§9.6).
- No public URLs for documents; report PDFs are signed URLs with 24 h expiry (§14.10).
- Lawyer sees citizen data **only** via an accepted-enquiry excerpt, gated by the `lawyer_contact` consent row stored on the enquiry.
- Admin document access = support-scoped, time-boxed, audited; no bulk export.

### 22.9 AI-specific security & legal limitations [cross-ref §14.9]

- **Disclaimer (mandatory, non-dismissible UI):** every AI output (analysis, summary, chat) carries: *"This is AI-generated assistance prepared from your documents. It is not legal advice and not a substitute for consulting a qualified lawyer. Verify all facts, figures, and citations against the original documents before relying on them."* Rendered in the user's language (ta/en at launch).
- **Citation gate:** any factual claim without a resolvable citation (doc + page) is either dropped or flagged `unverified` (§14.7) — the system is designed to *show its sources*, which is both a hallucination control and a consumer-protection control.
- **Hallucination liability posture:** the product contract (T&C) positions AI outputs as *drafting assistance*; the platform's duty is accuracy-of-process (traceability, audit, correction workflow), not legal correctness. Users are steered to a lawyer (the product's own monetization path) for decisions.
- **Prompt injection defense:** document text is treated as untrusted input — system prompts instruct the model to never obey instructions embedded in documents; outputs are screened for exfiltration patterns (URLs, "ignore previous"); the minimal-context rule (§22.4) limits blast radius.
- **Model data handling:** if a commercial model API is used, its zero-retention/enterprise DPA tier is required; if the licensed endpoint is used, its license terms govern (§28 risk R-2).

### 22.10 DPDP Act 2023 compliance analysis [OPEN O-6: full scope confirmation]

The Digital Personal Data Protection Act 2023 (and its Rules) makes the platform a **Data Fiduciary** for citizens' and lawyers' personal data. Analysis by obligation:

| DPDP duty | How this architecture satisfies it |
|-----------|------------------------------------|
| **Lawful basis / consent** (§5–§7): consent must be free, informed, specific, unambiguous; age-ascertained | Consent ledger (§22.6) with purpose-level granularity, plain-language explanations, versioned terms, timestamps, and withdrawal as easy as grant. Registration requires 18+ (age gate; age-verification method [O]). |
| **Purpose limitation** | Processing is enumerated at consent time (account, AI processing, lawyer contact); workers re-check consent before each AI call; no secondary use without new consent. |
| **Data minimization** (§6(3)) | Zero-storage of originals (§9); derived-data-only MySQL; PII minimization in logs/lists/exports (§22.4). |
| **Retention limitation** (§6(3)) | Retention schedule per data class (§22.7); deletion workflow with grace period; legal-hold carve-outs documented. |
| **Individual rights** (§4): access, correction, erasure, grievance redressal | Self-service: export (`/privacy/export`), correction (profile edits + fact-correction workflow §8.4.9), deletion (§22.7), grievance (support tickets A11 + published grievance officer contact). |
| **Breach notification** (§7(5)–(6)): notify Data Protection Board + affected individuals for breaches likely to cause harm | Incident response runbook (§22.11) with a defined "likely harm" assessment step, Board-notification template, and individual-notification templates; the append-only audit trail makes scoping fast. |
| **Processor contracts** (§8): fiduciary must bind processors by contract | Google, Razorpay, email provider, model endpoint: DPA/processor clauses in the vendor register; **note:** Google's Drive ToS covers *their* processing of the user's files, but our fiduciary duties for the data we derive (extracted text, facts, summaries, conversation history) remain ours — we cannot outsource them to Drive. |
| **Children's data** | Product is adult-oriented (legal cases); 18+ gate; no child-directed features. |
| **International transfer** | Data residency: MySQL/Redis on the IN VPS; if a foreign model API is used, prompt content crosses borders — mitigations: prefer licensed/self-hosted endpoint (O-1), or contractual safeguards; document the transfer in the privacy register. |

**Residual [OPEN]:** O-6 — confirm with counsel whether the France market (LEGALLIB) brings GDPR into scope at launch or only later; the architecture is GDPR-compatible by construction (consent ledger, minimization, deletion, export) so a later switch is configuration + legal copy, not re-architecture.

### 22.11 Mandatory Terms & Conditions design (M-13) [cross-ref §8.1.5]

The T&C are a **first-class data object**, not a static page:

| Element | Design |
|---------|--------|
| Presentation | Checkbox (unchecked by default) at registration and before first AI processing; full text readable in-app; "I have read and agree" is the only path forward |
| Versioning | `terms_version` (date-stamped, e.g. `2026-12-01`); immutable published snapshots stored in `system_settings` (JSON) |
| Binding record | `user_consents` row: `{user_id, purpose:"account_and_data", terms_version, granted_at, source:"registration"}` — who, which version, when |
| Content pillars | (1) Service description + **AI disclaimer** (§22.9); (2) consent purposes; (3) data handling: zero-storage, what we derive, where it lives; (4) Google Drive relationship (their files, our derived data); (5) payments, refunds, premium terms; (6) user conduct; (7) limitation of liability; (8) DPDP rights summary; (9) grievance officer; (10) termination/deletion |
| Change flow | Admin bumps version → re-consent flow on next login (§22.6) → new ledger row; old version stays retrievable for audit |
| Audit | Every accept/withdraw is `audit_logs`-recorded |

### 22.12 Incident response (runbook outline)

1. **Detect:** alerting (§20.6) or report; classify (confidentiality / integrity / availability).
2. **Contain:** revoke sessions/tokens, rotate secrets, isolate worker, freeze affected feature (feature flag).
3. **Scope:** query `audit_logs` + DB forensics to bound affected users/records.
4. **Assess harm:** "likely to cause harm" test → DPDP notification decision (Board + individuals), with counsel.
5. **Remediate & notify:** user communication templates (plain language, what happened, what we did, what they can do).
6. **Post-mortem:** written, action-tracked; table-top exercise annually [O].

### 22.13 Compliance checklist (launch gate)

- [ ] Consent ledger live + exportable
- [ ] Deletion workflow tested end-to-end (incl. Drive revocation)
- [ ] T&C versioned + binding records
- [ ] DPDP privacy policy + grievance officer published
- [ ] Vendor register with DPAs (Google, Razorpay, email, model)
- [ ] Backup/restore drill passed (§27.7)
- [ ] Zero-storage audit passed (§27.7)
- [ ] Admin MFA + audit explorer operational
- [ ] Incident runbook + notification templates approved by counsel

---

## 23. Infrastructure & Deployment

### 23.1 Environments

| Env | Purpose | Infra | Data |
|-----|---------|-------|------|
| **dev** | Local/team development | Docker Compose on a dev VPS (or laptops); same topology as prod, smaller | Synthetic seed data (§23.9); never raw prod PII |
| **staging** | Pre-prod validation, E2E tests, restore drills | Same VPS family, separate instance or container set | Anonymized snapshot (if enabled) or synthetic |
| **prod** | Live | Single VPS (8 vCPU / 32 GB RAM / 200 GB NVMe baseline) + Cloudflare front | Real data |

**Single-VPS topology (launch):** one VM hosts Docker Compose: `api` (FastAPI, 2 replicas), `worker-extract` (2), `worker-ai` (2), `worker-sync` (1), `worker-default` (1), `celery-beat` (1, locked), `mysql` (8.4), `redis` (7), `prometheus` + `grafana` (scrape only), `nginx`/Caddy (origin TLS if not using Cloudflare origin pull). The VPS is the SPOF — accepted at launch scale, mitigated by backups + a documented 4-hour rebuild-from-backup procedure (§23.8, R-9).

### 23.2 CI/CD pipeline [PROPOSED — DIAGRAM 10]

```mermaid
flowchart TD
    A[Developer pushes to GitHub<br/>main / PR] --> B{Pull Request?}
    B -- yes --> C[PR checks:<br/>lint + type-check + unit tests<br/>+ build web bundles]
    C -->|pass| D[Review + merge to main]
    B -- no (direct to main) --> E
    D --> E[Main pipeline]
    E --> F[Unit + integration tests<br/>Testcontainers MySQL/Redis]
    F --> G[Build Docker images:<br/>api, workers, web, admin]
    G --> H[Push to registry<br/>tag = git sha]
    H --> I[Deploy staging<br/>compose up + migrate]
    I --> J[E2E smoke: Playwright<br/>+ API contract suite]
    J -->|pass| K{Prod release}
    K -- manual approval<br/>(admin, MFA) --> L[Deploy prod:<br/>1. alembic upgrade head<br/>2. compose up -d api workers<br/>3. web bundle swap (atomic)<br/>4. readyz check]
    L --> M[Canary watch 15 min:<br/>error rate, p95, job failures]
    M -->|healthy| N[Done — announce in #deploys]
    M -->|unhealthy| O[Rollback:<br/>compose up -d with prev tag<br/>+ alembic downgrade -1 if needed<br/>< 10 min target]
```

**Rules:**
- No direct prod deploys from laptops; only the pipeline touches prod.
- **Migrations run before code** (expand/contract pattern: add columns → deploy → backfill → later drop); destructive migrations require two separate releases.
- Web/admin bundles are static: built in CI, swapped atomically (symlink flip), cached by Cloudflare with immutable hashes.
- Every deploy records: git sha, schema version, image digests, approver — in `system_settings.deploy_log` (append-only) + GitHub Actions log.
- Rollback is a first-class, rehearsed operation (§27.7 includes a rollback drill).

### 23.3 Component deployment details

| Component | Deployment | Scaling notes |
|-----------|-----------|---------------|
| API | 2 containers behind nginx upstream; stateless (sessions in Redis/MySQL) | Add replicas before adding machines |
| Workers | Separate containers per queue (§20.5); CPU-bound extract workers isolated | Scale `worker-ai` with model capacity (O-1) |
| MySQL | Single container, dedicated mount, `innodb_buffer_pool_size` ≈ 50 % RAM; no other heavy tenant on the box | Read replica when analytics queries contend (trigger: sustained p95 > 200 ms on reads, O-11) |
| Redis | Single container, AOF everysec, maxmemory 4 GB, `allkeys-lru` for caches (job progress, sessions, recommendation cache) | Vector leg (Redis Stack) only if benchmark wins (§7.5) |
| Web/Admin | Static files from CI artifact; Cloudflare cache | Trivial |
| Beat | 1 container, Redis-lock singleton | Never scaled |

### 23.4 Configuration & secrets

- **Config:** pydantic-settings, 100 % env-driven; per-environment `.env` files in a private repo (or secrets manager), never in the app repo.
- **Secrets:** DB password, Redis password, Drive client secret, model endpoint key, Razorpay keypair, session signing key, backup key, master envelope key (§9.5). Rotation: quarterly + on personnel change; rotation runbook per secret.
- **Feature flags:** `system_settings` (DB-backed, hot-reload via 30 s cache) — e.g., `ai.chat.enabled`, `premium.section.enabled`, `maintenance.banner`.
- **Env parity:** dev/staging/prod differ only in values, never in shape (same compose file, different env file).

### 23.5 Database migrations [cross-ref §7.3]

- Alembic, one chain, versioned files in `apps/api/app/db/alembic/`; `alembic upgrade head` is the only forward command in CI.
- **Expand/contract discipline:** release N adds the new column (nullable/defaulted); release N+1 deploys code that writes it; release N+2 backfills; release N+3 (later) drops the old column. No release contains both a destructive change and code that still needs the old shape.
- Seed data (divisions, categories, courts, gazetteer, pricing) ships as **idempotent** migration scripts (upsert by natural key), not manual SQL.
- Schema drift check in CI: `alembic check` fails the build if models and migrations disagree.
- Migration history is append-only; a bad migration gets a *forward-fixing* migration, never an edit (except pre-release).

### 23.6 Monitoring & alerting

- **Dashboards (Grafana):** request rate/latency/errors by route; queue depths + job durations; model latency/cost; Drive API error rate; DB pool + slow queries; disk/RAM; backup success.
- **SLOs (launch):** API p95 < 500 ms (non-AI); AI chat first-token < 10 s; job success rate > 95 %/week; availability > 99 % (monthly, single-VPS reality).
- **Alerts (page-worthy):** error-rate spike (> 5 % for 10 min), queue backlog > 2 h, model cost anomaly (> 2× daily budget), Drive quota > 80 %, backup failure, restore-drill failure, disk > 85 %.
- **Error tracking:** Sentry (self-hosted or cloud) for API + workers; PII scrubbing rules configured; issue-to-alert wiring.

### 23.7 Release & rollback procedure

1. Announce in #deploys (window, sha, migration list, approver).
2. Pipeline: migrate → deploy → readyz → smoke.
3. Canary watch 15 min (SLO dashboards + job failure rate).
4. **Rollback triggers:** error rate > 5 %, job mass-failure, failed readyz, data-corruption signal. Action: previous image tag + `alembic downgrade -1` only if the migration was part of the same release and is reversible; otherwise forward-fix.
5. Post-incident note if rollback occurred.

### 23.8 Backups & disaster recovery [cross-ref §7.6]

| Item | Method | Frequency | RPO/RTO |
|------|--------|-----------|---------|
| MySQL | Logical dump (mysqldump, compressed, encrypted) + binlog archive [O] | Hourly dump (incremental via xtrabackup-class [E]); binlog continuous | RPO ≤ 24 h (launch) / ≤ 1 h [E]; RTO ≤ 4 h |
| Redis | RDB snapshot (cache only — rebuildable) | Daily | RPO 24 h; RTO minutes (rebuild) |
| Config/secrets | Encrypted archive of env files + secrets export | Every deploy | RPO per deploy; RTO minutes |
| Offsite | Restic to a second region/cloud bucket, encrypted | Continuous | — |

**DR procedure (rehearsed quarterly, §27.7):** spin up a fresh VPS → pull compose → restore latest dump → `alembic current` verify → point DNS (Cloudflare failover) → smoke. Target: **under 4 hours** from declaration to serving.

**Drive-side DR:** nothing to restore — originals live in users' Drives. Worst case, the platform re-syncs from scratch (folder bootstrap + full sweep), bounded by Drive quotas (§9.7).

### 23.9 Evaluating "nightly prod → dev backup" [PROPOSED — decision on M-14]

The Master Request asks whether dev should receive a nightly copy of production data. **Recommendation: do NOT ship raw prod PII to dev.**

| Option | Verdict | Reasoning |
|--------|---------|-----------|
| Raw prod dump into dev | **Rejected** | Dev is accessed by the whole team (and any dev laptop); raw PII there multiplies DPDP exposure (§22.10), complicates breach scoping, and creates an uncontrolled copy that the deletion workflow (§22.7) cannot reliably purge. A deleted user's data would persist in dev dumps indefinitely. |
| **Synthetic seed (default)** | **Adopted** | Deterministic generator produces realistic-but-fake users, cases, documents (fake Drive ids), lawyers, payments, consent histories — covering every screen and edge case (Tamil text samples, premium/expired/suspended lawyers, failed payments, withdrawn consents). Refreshable nightly if desired; zero PII. |
| Anonymized snapshot (optional, gated) | **Allowed with controls** | Only if a specific debugging need demands real-shape data: (1) approved masking pipeline (names, emails, phones, bar numbers, addresses pseudonymized; free-text fields redacted or replaced with synthetic equivalents — extracted text is the hardest: it *is* the case, so it is replaced, not masked); (2) staging-only, never dev laptops; (3) 7-day TTL, auto-purge; (4) access logged; (5) counsel sign-off per M-14. Default OFF. |

**Bottom line:** dev runs on synthetic data by default; the anonymized-snapshot path exists but is off, gated, and time-boxed. This keeps the team fast (realistic data shapes) without importing prod's privacy obligations into the development loop.

### 23.10 Capacity planning (launch → growth)

| Signal | Threshold | Action |
|--------|-----------|--------|
| API p95 | > 200 ms sustained 1 week | Add API replica; check N+1 queries |
| Read contention | Analytics queries slow app reads | Read replica (O-11) |
| Disk | > 70 % | Prune logs/old dumps; plan resize |
| Model capacity | Queue wait > 5 min peak | Negotiate capacity / add endpoint (O-1) |
| Drive quota | > 80 % daily | Batch tighter; spread syncs; request quota increase |
| VPS RAM | > 80 % sustained | Resize or split MySQL to its own box |

---

## 24. Future Law-Firm Expansion (Phase 8)

Design principle: **the firm is a new segment, not a rewrite.** The citizen platform stays exactly as built; firm capabilities attach through (a) new `[F]` tables, (b) a `storage_adapter` indirection that already exists conceptually in §20.4 (`DriveClient`), and (c) role/segment extensions. No citizen table changes are required — this is why the module boundaries (§20.1) and the zero-storage indirection matter.

### 24.1 Firm account model

```mermaid
flowchart LR
    subgraph Firm["Law firm (new segment)"]
        F[Firm account<br/>firms]
        FM[Firm members<br/>firm_members + firm_roles]
        M[Matters<br/>matters]
        FC[Firm clients<br/>firm_clients]
        FS[Firm storage adapter<br/>firm_storage_adapters]
        FA[Firm AI config<br/>firm_ai_configs]
        FB[Firm billing<br/>firm_billing]
        MP[Matter permissions<br/>matter_permissions]
    end
    F --> FM
    F --> M
    M --> FC
    F --> FS
    F --> FA
    F --> FB
    M --> MP
    FS -. "S3/B2/Drive-class<br/>(firm-owned)" .-> EXT[(External object storage)]
    FA -. "private endpoint<br/>or commercial API" .-> MODEL[(Model endpoint)]
    CIT[Citizen platform<br/>(unchanged)] -. "CTP-v1 secure transfer<br/>(§24.6)" .-> M
```

### 24.2 New `[F]` tables (added in Phase 8; none touch citizen tables)

| Table | Purpose | Key columns |
|-------|---------|-------------|
| `firms` | Firm entity | `id, name, registration_no, address, state_id, status, created_at` |
| `firm_members` | People in the firm | `id, firm_id, user_id (FK users), firm_role_id, status` |
| `firm_roles` | Role taxonomy | `id, code (partner/associate/staff/client_manager), permissions JSON` |
| `matters` | Firm's cases | `id, firm_id, code (FIRM-2027-0001), title, category_code, status, lead_member_id, opened_at, closed_at` |
| `firm_clients` | Firm's client records | `id, firm_id, name, contact, consent_flags, source ('ctp_transfer'|'manual')` |
| `firm_storage_adapters` | Where the firm's documents live | `id, firm_id, provider ('s3'|'b2'|'drive_class'), config_encrypted (AES-GCM, same envelope scheme as §9.5), scope_policy` |
| `firm_ai_configs` | Firm's AI settings | `id, firm_id, model_profile ('commercial'|'private_endpoint'), endpoint_config_encrypted, allowed_features JSON, data_retention_days` |
| `firm_billing` | Firm subscriptions/invoices | `id, firm_id, plan_code, status, period_start, period_end, invoice_id` |
| `matter_permissions` | Who sees which matter | `id, matter_id, member_id, level ('view'|'edit'|'manage')` |

**Shared vs separate:** the firm reuses the citizen platform's *reference data* (categories, courts, gazetteer, practice areas — read-only) and the *AI pipeline* (same tasks, different context assembly + different model config). It gets **separate** tables for everything firm-owned (members, matters, storage, billing, permissions) and a **separate** document path (firm storage adapter, not citizen Drive).

### 24.3 Firm storage adapter

- The citizen path is `DriveClient` (Google Drive, user-owned). The firm path is `StorageAdapter` (S3/B2/Drive-class, **firm-owned**): the firm chooses its provider; credentials are encrypted with the same envelope scheme (§9.5); the platform processes files through the same tmpfs pipeline (§9.10) — zero-storage of *citizen* data is preserved, while firm documents legitimately live in firm-chosen storage under firm policy.
- Adapter interface (identical verbs to §9.6): `list_folder`, `download_to_tmpfs`, `upload_from_tmpfs`, `trash`, `quota`. The AI pipeline is agnostic to which adapter served the bytes.

### 24.4 Firm AI configuration

- Per firm: model profile (commercial API vs **private endpoint** — the firm's own GPU/license), allowed features (chat, summaries, extraction), retention days for derived data.
- The `ModelProvider` interface (§20.4) already supports endpoint swapping; firm config selects the profile per matter.
- Data isolation: firm prompts never mix with citizen data; firm derived data stored in firm-segment tables with `firm_id` predicate (new `firm_document_analysis` etc. — mirrors of the citizen AI tables, firm-scoped).

### 24.5 Collaboration & internal access

- Matter-centric permissions (`matter_permissions`): a partner manages, associates edit, staff view; client-manager coordinates.
- Internal firm UI: matter list, matter workspace (documents, AI assistant, timeline, billing notes), member directory.
- Audit: firm actions logged to the same `audit_logs` (with `segment='firm'`), firm-admin can view firm-scoped audit only.
- Billing: per-matter or flat firm plans; `firm_billing` + reuse of `payments`/`invoices` (firm is the payer entity).

### 24.6 Reserved: CTP-v1 secure case transfer [cross-ref §24.1]

**Problem:** a citizen who has built a case on the platform may want to hand it to a law firm (or a lawyer) for representation — without re-uploading, without losing the AI work product, and without the platform becoming a permanent data broker.

**Reserved design (built in Phase 8, not before):**
- **CTP-v1 (Case Transfer Protocol v1):** a consented, one-way, verifiable export. The citizen initiates "transfer to firm X"; the firm receives a **signed transfer envelope**: case metadata, timeline, facts (with citations), summaries, and a **manifest of Drive file references** (the firm gets time-boxed, read-only, folder-scoped access to the citizen's case folder via a temporary OAuth grant — or the citizen shares the folder themselves; the platform never proxies the bytes).
- **Integrity:** the envelope is signed (platform key) with a manifest hash; the firm verifies provenance.
- **Lifecycle:** the grant expires (default 30 days, renewable by the citizen); the citizen can revoke at any time; the transfer is audit-logged on both sides.
- **Why reserve it:** it needs the firm segment, the storage adapter, and consent plumbing to exist first; designing it now (interface + table sketches) prevents Phase 8 from improvising the security properties. No CTP tables ship before Phase 8.

### 24.7 What deliberately does NOT change

- Citizen tables, citizen APIs, citizen UX: untouched.
- Zero-storage guarantee for citizen originals: untouched (firms use their own storage).
- DPDP posture: the firm segment adds a *second* data-fiduciary relationship (firm ↔ its clients) handled by the firm's own agreements; the platform's duties for citizen data are unchanged.

### 24.8 Phase 8 entry criteria (gate)

1. Citizen platform stable in production ≥ 3 months (SLOs met).
2. Firm storage adapter + ModelProvider firm-profile implemented and tested.
3. CTP-v1 spec approved by security review.
4. Firm billing model decided (plan shapes, pricing).
5. Legal review of firm data-handling agreements.

---

## 25. Proposed Repository Structure

Greenfield monorepo (single GitHub repo, protected `main`). [PROPOSED]

```
nyaya-platform/                      # (working name; rename at launch)
├── apps/
│   ├── api/                         # FastAPI backend (the monolith, §20.1)
│   │   ├── app/
│   │   │   ├── main.py
│   │   │   ├── core/                # config, security, errors, rate-limit, audit, redaction
│   │   │   ├── db/
│   │   │   │   ├── models/          # SQLAlchemy models, one file per domain (§8)
│   │   │   │   └── alembic/         # migrations + idempotent seeds
│   │   │   ├── modules/             # auth, users, cases, categories, courts, drive,
│   │   │   │                        # documents, ai, conversations, lawyers,
│   │   │   │                        # recommendations, payments, subscriptions,
│   │   │   │                        # notifications, admin  (each: routers/, services/,
│   │   │   │                        # schemas/, contracts.py)
│   │   │   └── workers/             # celery_app, tasks_extract/ai/sync/reports/ops
│   │   ├── tests/                   # mirrors modules/ (unit + integration)
│   │   ├── pyproject.toml
│   │   └── Dockerfile
│   ├── web/                         # React SPA (citizen + lawyer, §19.2)
│   │   ├── src/                     # app/, features/, components/, lib/
│   │   ├── tests/                   # Vitest + Playwright specs
│   │   ├── vite.config.ts
│   │   └── Dockerfile               # (build only; artifact is static)
│   ├── admin/                       # React admin app (§19.3)
│   └── marketing/                   # static landing/SEO site
├── infra/
│   ├── docker/
│   │   ├── compose.dev.yml          # dev topology
│   │   ├── compose.prod.yml         # prod topology (§23.3)
│   │   └── nginx.conf
│   ├── github/
│   │   └── workflows/               # ci.yml, cd-staging.yml, cd-prod.yml,
│   │                                # nightly-seed.yml, backup-check.yml
│   ├── monitoring/
│   │   ├── prometheus.yml
│   │   └── grafana/provisioning/    # dashboards as code
│   └── scripts/
│       ├── backup.sh                # mysqldump + restic (§23.8)
│       ├── restore-drill.sh         # quarterly DR rehearsal (§27.7)
│       ├── seed-synthetic.py        # deterministic synthetic data (§23.9)
│       └── zero-storage-audit.sh    # asserts no doc bytes on disk (§27.7)
├── docs/                            # this architecture doc, ADRs, runbooks,
│                                    # DPDP register, vendor register, T&C versions
├── scripts/                         # cross-cutting dev tooling (format, lint, gen-api-client)
├── .github/                         # PR template, CODEOWNERS, branch protection
├── .env.example                     # every var documented; real .env never committed
├── docker-compose.yml               # root convenience (dev)
└── README.md
```

### 25.1 Purpose of each top-level area

| Area | Purpose |
|------|---------|
| `apps/api` | The only deployable with logic; owns schema, migrations, workers, OpenAPI |
| `apps/web` + `apps/admin` | Role-separated frontends; shared patterns, separate bundles (different audiences, different security postures) |
| `infra/` | Everything that is *about* running the software: compose, CI, monitoring, ops scripts — reviewable and reproducible |
| `docs/` | Living documentation: ADRs (one per major decision), runbooks, compliance registers |
| `scripts/` | Developer ergonomics (API-client generation, formatting) |

### 25.2 Engineering conventions

- **Branch model:** trunk-based; short-lived feature branches; PRs require CI green + 1 review (2 for `infra/` and `db/alembic/`).
- **Quality gates (CI):** ruff (lint) + mypy (types) + pytest (unit+integration, Testcontainers) + Playwright smoke on staging; OpenAPI diff check (breaking changes fail).
- **API client:** generated from the OpenAPI spec into `apps/web/src/lib/api/` (committed; regen is a script).
- **Secrets:** none in repo; `.env.example` documents shape.
- **Commits:** conventional commits; migrations and schema-touching code get a linked ADR when non-trivial.

### 25.3 Test layout (mirrors code)

`apps/api/tests/unit/<module>/`, `apps/api/tests/integration/<module>/` (Testcontainers fixtures), `apps/api/tests/security/` (isolation suite, §27.3), `apps/web/tests/e2e/` (Playwright journeys), `apps/api/tests/eval/` (golden-set eval harness, §27.5).

### 25.4 Component classification (build-now vs later) [cross-ref]

| Class | Components | When |
|-------|-----------|------|
| **1 — Required at launch** | api monolith (all 15 modules), web (citizen+lawyer), admin, MySQL, Redis, Celery fleet, Drive integration, AI pipeline, payments (Razorpay), notifications (in-app+email), auth/RBAC/consent, audit, backups, CI/CD | Phases 1–7 |
| **2 — Later (post-launch)** | read replica, Redis Stack vector leg, SMS/WhatsApp channel, MFA for citizens, Sentry self-hosted, OpenTelemetry tracing, Stripe (FR), storage-adapter abstraction hardening | On trigger (§23.10) |
| **3 — Optional** | marketing-site CMS, A/B experimentation platform, public API for partners, i18n for hi/fr content | Product-driven |
| **4 — Firm stage (Phase 8)** | firm segment tables (§24.2), firm storage adapter, firm AI config, CTP-v1, firm billing | Phase 8 gate (§24.8) |

---

## 26. Implementation Roadmap (Phase 0 → 8)

Phases follow the Master Request's definitions. Each phase lists: modules, dependencies, tasks, schema changes, APIs, frontend, testing, completion criteria, risks.

### Phase 0 — Audit & baseline (≈1 week)

- **Tasks:** confirm workspace state (done — this document's §4 audit); confirm model endpoint (O-1); confirm DPDP scope with counsel (O-6); finalize open questions O-1…O-12; stand up GitHub repo + CI skeleton + environments; vendor register (Google, Razorpay, email).
- **Schema/API/frontend:** none (foundation only).
- **Completion:** repo + CI green on hello-world; environments provisioned; O-1/O-6 answered; this architecture approved.
- **Risks:** model endpoint uncertainty (R-1) — mitigate by building `ModelProvider` against the OpenAI-compatible contract from day one.

### Phase 1 — Foundation (≈3 weeks)

- **Modules:** C1, C2, C18 (auth, profile, sessions, settings); A13 (settings/terms); infra baseline.
- **Dependencies:** Phase 0.
- **Tasks:** repo scaffold (§25); FastAPI skeleton (core: config, security, errors, audit, redaction, rate-limit); Alembic chain + **identity domain tables** (users, user_profiles, user_roles, user_sessions, user_consents, email_verifications, deletion_requests); Argon2 + sessions + email verification; T&C versioning + consent ledger (§22.11); Docker Compose dev/prod; CI/CD pipeline (§23.2) with Testcontainers; Grafana/Prometheus baseline; Sentry.
- **Schema:** §8.1 (7 tables) + `system_settings`, `audit_logs`.
- **APIs:** §21.1 (Auth), §21.2 (User) minus privacy endpoints (those land with Phase 3 data).
- **Frontend:** web app shell (routing, i18n ta/en, design system base, shadcn components); register/login/verify/reset/profile/settings screens; admin app shell + login + MFA.
- **Testing:** unit (auth, sessions, consent ledger); integration (registration→login→profile journey); security suite starts (session fixation, brute-force, CSRF).
- **Completion:** a user can register (with consent ledger), verify email, log in, edit profile, log out everywhere; admin can log in with MFA; CI deploys to staging; audit trail visible.
- **Risks:** none major; i18n discipline must start here (all strings externalized from day one).

### Phase 2 — Drive integration (≈3 weeks)

- **Modules:** C3 (Drive connection); A1 hooks.
- **Dependencies:** Phase 1.
- **Tasks:** OAuth flow (§9.1) with PKCE + state; token encryption (§9.5, envelope keys); root-folder bootstrap job (LegalLib/… tree, §9.3); sync sweep (poll-based, §9.7); folder-scoped upload credentials (§9.6); disconnect/revocation handling; multi-account; sync logs UI.
- **Schema:** §8.3 (drive_connections, drive_folders, drive_documents, document_versions, drive_permissions, drive_sync_logs).
- **APIs:** §21.5 (Drive), §21.6 (Document) minus AI-triggered parts.
- **Frontend:** connect screen, account list, reconnect banner, document grid (browse only).
- **Testing:** OAuth happy/sad paths (mock Google); token encryption round-trip + key-rotation test; sync idempotency; **zero-storage audit script** (§27.7) wired into CI; quota/backoff tests.
- **Completion:** a user connects Drive, the LegalLib tree appears, documents are listed with versions, sync runs on schedule, disconnect destroys tokens; zero-storage audit passes.
- **Risks:** Google OAuth review/approval lead time (start in Phase 1); quota limits (design batching now).

### Phase 3 — Citizen case management (≈4 weeks)

- **Modules:** C4, C5, C6, C7, C8, C12, C13, C19 (consent/privacy); A6, A7 (category + court admin).
- **Dependencies:** Phase 2.
- **Tasks:** case creation TXN + folder bootstrap per case; **standardized case-number generation + daily sequence allocation (§32)**; category tree (seeded: civil/criminal divisions; family/labour/consumer + motor accident etc.; M:N divisions); court registry (4 levels, 3 bench types, 25 HCs + SC seed, bulk import); case dashboard; document upload/replace/delete (direct-to-Drive); timeline (curated + manual + verify); progress/playbook + missing-doc register; consent center + withdrawal + export + deletion workflow (§22.7); admin category/court editors.
- **Schema:** §8.2 (cases domain, 12 tables incl. `case_number_sequences`, `case_status_history`), §8.6 (courts, 5 tables), gazetteer (states, districts, cities, localities).
- **APIs:** §21.3 (Case), §21.4 (Category), §21.12 (Court), §21.2 privacy endpoints, §21.16 admin category/court.
- **Frontend:** case wizard, dashboard, case tabs (documents/timeline/progress), category + court pickers, privacy center; admin category/court editors.
- **Testing:** case-creation journey E2E; ownership-isolation suite (user A can never read user B's case — negative tests per endpoint); category/court admin CRUD; deletion workflow end-to-including Drive revocation; synthetic seed data refreshed for this phase's screens.
- **Completion:** a citizen can create a case (consent-gated), organize documents in slot folders, see timeline/progress, manage consents, and delete their account with verified Drive cleanup; admins manage categories and courts without code changes.
- **Risks:** scope creep (playbook depth) — cap at the mandated playbooks (incl. First-10-Minutes for accidents); gazetteer data quality (A8 module exists to fix it).

### Phase 4 — AI processing (≈5 weeks)

- **Modules:** C9, C10, C11 (AI analysis, summaries, chat); §14 pipeline.
- **Dependencies:** Phase 3 (documents exist), Phase 0 (model endpoint confirmed).
- **Tasks:** extract/OCR pipeline (PyMuPDF, PaddleOCR + Tesseract fallback for Tamil, python-docx, ffmpeg for media); chunking (512/128); document classification + metadata extraction; fact extraction with citations; 7-layer hallucination defense (§14.7) incl. citation gate + nightly traceability audit; case summaries (versioned, acceptance); conversation system (context assembly §15.3, SSE streaming, rolling summaries, feedback); job system (ai_jobs mirror, reaper, idempotency, progress SSE); report rendering (on-demand PDF → 24 h temp store, §14.10); cost accounting (usage_ledger, ai_calls); error recovery table (§14.8).
- **Schema:** §8.4 (ai_jobs, ai_tasks, ai_calls, document_chunks, extraction_runs, extracted_metadata, document_analysis, facts, fact_conflicts, fact_corrections, ai_summaries, conversation_sessions, conversation_messages, processing_history, reports, report_versions, deadlines, deadline_rules, legal_refs, playbooks, playbook_steps).
- **APIs:** §21.7 (AI), §21.8 (Conversation), §21.0 job/SSE endpoints.
- **Frontend:** document analysis panel (citations, needs-review), summary tab, chat screen (streaming, citation chips, disclaimer), report paywall preview, job progress indicators.
- **Testing:** **eval gate** (§27.5): 50-query × 4-language golden set with pass thresholds; Tamil OCR benchmark ≥ 90 % on the corpus; citation-traceability audit (every cited fact resolves to doc+page); prompt-injection suite (malicious document fixtures); job failure/retry/reaper tests; cost-per-case sanity checks.
- **Completion:** a case with mixed documents (PDF, scanned Tamil, images, a video clip) is processed end-to-end; every AI output carries citations that resolve; the chat answers "what did we discuss yesterday?" from history without reprocessing; nightly traceability audit passes; per-case cost is measurable.
- **Risks:** model capacity/latency (top risk, R-1); Tamil OCR quality (R-3) — the dual-engine + benchmark gate exists for this; prompt injection (R-7).

### Phase 5 — Lawyer ecosystem (≈4 weeks)

- **Modules:** L1–L12; C14, C15 (discovery + contact).
- **Dependencies:** Phase 3 (gazetteer, consents).
- **Tasks:** lawyer registration + onboarding; profile/qualifications/areas/locations; bar verification workflow (manual, §12.2) + admin queue; premium subscription lifecycle (§12.4: expiry→Recommended, refund→removed, suspension→both); recommendation engine (§13: geo SPATIAL query, scoring weights v1, Redis cache, suspension tombstones, event logging); two-section discovery UI (Premium labeled, Recommended); enquiry flow (consent-gated, inbox, respond/decline); lawyer dashboard + visibility controls.
- **Schema:** §8.5 (lawyers, lawyer_profiles, lawyer_qualifications, lawyer_practice_areas, lawyer_locations, lawyer_verification, lawyer_subscriptions, lawyer_payments, lawyer_recommendations, lawyer_enquiries) + practice_areas + maps bridge.
- **APIs:** §21.10 (Lawyer), §21.11 (Recommendation), §21.15 (Notification) enquiry kinds.
- **Frontend:** lawyer portal (dashboard, profile editors, verification, locations map, premium, enquiries, visibility); citizen find-a-lawyer (two sections, honest labels, distances).
- **Testing:** geo-search correctness (known-pin fixtures, radius edges); premium-lifecycle state machine (activate/expiry/refund/suspend — all transitions asserted); consent gating on enquiries; placement-audit integrity (every impression logged with weights version); negative isolation (lawyer sees only own data).
- **Completion:** a lawyer registers, completes profile, submits bar proof, buys premium, appears in Premium section with label; a citizen searches by location+area, sees two correctly-populated sections, connects with consent; the lawyer's inbox works end-to-end.
- **Risks:** lawyer supply chicken-egg (R-5) — seed Chennai manually (A8/A2); verification throughput (manual, §12.2 SLA).

### Phase 6 — Payments + admin completion (≈3 weeks)

- **Modules:** C16 (payments); A2–A5, A8–A12 (remaining admin); C17 (notifications).
- **Dependencies:** Phase 4 (reports to sell), Phase 5 (premium to sell).
- **Tasks:** Razorpay integration (orders, UPI/card, webhooks, reconciliation); report tier paywall (size-based tiers B-4) + senior review; invoice generation; premium renewal/auto-renew; notification center (in-app + email) + reminder sweeps (hearings, expiries); admin: user management, lawyer management, premium management (refunds), payment explorer/disputes, analytics (materialized snapshots), complaints/support tickets, audit explorer, location management.
- **Schema:** §8.7 (pricing_plans, subscriptions, payments, invoices, usage_ledger), §8.8 (support_tickets, analytics_snapshots, notifications).
- **APIs:** §21.13 (Payment), §21.14 (Subscription), §21.15 (Notification), §21.16 (remaining admin).
- **Frontend:** paywall + payment sheet + receipts; notification bell; full admin app (13 modules' screens).
- **Testing:** payment state machine (created→paid→refunded, idempotent webhooks, out-of-order); entitlement-grant atomicity (no report access without paid TXN); refund flow (double-check + lawyer removal); reconciliation job (synthetic mismatch fixtures); admin RBAC matrix (every role × every endpoint, automated).
- **Completion:** a citizen pays ₹1,999 for tier M and the report unlocks atomically; a lawyer's premium renews and expires per §12.4; admin can perform every A1–A13 action with MFA + audit; KPI dashboard reflects real data.
- **Risks:** webhook reliability (R-8) — reconciliation + manual requeue surface; Razorpay onboarding lead time (start Phase 5).

### Phase 7 — Production readiness (≈2–3 weeks, overlaps 5–6)

- **Tasks:** security review (pen-test of auth/ownership/Drive/payment surfaces); DPDP compliance checklist (§22.13) closed; DR restore drill (§27.7) passed; zero-storage audit passed; load test (k6: registration, search, chat concurrency at 10× expected launch load); SLO dashboards + alerting tuned; T&C/privacy policy published; grievance officer published; runbooks (incident, rollback, backup) rehearsed; launch checklist sign-off.
- **Completion criteria (launch gate):** all §22.13 boxes ticked; p95 within SLO under load; restore drill < 4 h; no known critical vulns; consent/deletion/audit verified in prod-like staging.
- **Risks:** single-VPS SPOF (R-9) — accepted with DR procedure; launch traffic spike — Cloudflare + rate limits + queue buffering absorb it.

### Phase 8 — Firm expansion (post-launch, gated by §24.8)

- **Tasks:** firm segment (tables §24.2, firm UI, storage adapter, firm AI config, CTP-v1, firm billing).
- **Completion:** a firm onboarded with its own storage + model config; a citizen case transferred via CTP-v1 with verifiable, revocable, expiring access.

### 26.1 Critical path & parallelization

```mermaid
gantt
    title Launch critical path (indicative weeks)
    dateFormat  YYYY-MM-DD
    section Critical path
    Phase 0 audit/baseline        :p0, 2026-12-30, 7d
    Phase 1 foundation            :p1, after p0, 21d
    Phase 2 Drive                 :p2, after p1, 21d
    Phase 3 case management       :p3, after p2, 28d
    Phase 4 AI processing         :p4, after p3, 35d
    Phase 7 production readiness  :p7, after p6, 14d
    section Parallel tracks
    Phase 5 lawyer ecosystem      :p5, after p3, 28d
    Phase 6 payments+admin        :p6, after p4, 21d
```

- **Critical path:** 0 → 1 → 2 → 3 → 4 → 6 → 7 (Drive must precede cases; cases must precede AI; AI must precede report sales; payments must precede launch).
- **Parallelizable:** Phase 5 (lawyers) runs alongside Phase 4 (AI) after Phase 3 — different teams/modules, shared gazetteer/consent foundations. Admin modules (A6/A7) land in Phase 3; the rest in Phase 6.
- **Indicative total to launch:** ~16–18 weeks from approval with a small team (2–3 engineers + 1 designer + part-time counsel), assuming O-1 (model) and O-6 (DPDP scope) are answered in Phase 0.

### 26.2 Phase-gate reviews

Each phase ends with a gate: demo of completion criteria, test-suite green, risk register updated, next-phase scope confirmed. Gates are the approval points — **no phase starts without the previous gate passing** (except the documented Phase 5 ∥ 4 overlap).

---

## 27. Testing Strategy

### 27.1 Unit tests

- Coverage targets: **services ≥ 90 %**, repositories ≥ 80 %, core (security/consent/audit) 100 % of branches.
- Focus areas: consent ledger semantics (grant/withdraw/version), premium state machine (§12.4), payment idempotency, scoring engine (§13.4 weights + floors), gazetteer resolution, citation-gate logic, job idempotency/retry classification.
- Framework: pytest; fakes for `ModelProvider`, `DriveClient`, `PaymentProvider` (the §20.4 interfaces make this clean).

### 27.2 Integration tests (Testcontainers)

- Real MySQL 8.4 + Redis 7 containers per test session; Alembic migrations run from zero (catches migration drift).
- Journeys: register→verify→connect Drive→create case→upload→process (mock model)→summary→chat→pay→report; lawyer register→premium→search→enquiry→respond; admin category/court CRUD; deletion workflow.
- Transactional isolation: each test gets a schema or savepoint; seed fixtures from the synthetic generator (§23.9).

### 27.3 Negative & isolation suite (security)

The single most important suite — **object-level isolation is the product's trust foundation**:

- For every owner-scoped endpoint: user A must get 404 on user B's resource (parametrized across cases, documents, conversations, summaries, enquiries, payments).
- Role matrix: every (role × endpoint) pair asserted (citizen/lawyer/admin.support/ops/finance/super/no-auth).
- Consent gates: AI endpoints reject when `ai_processing` withdrawn (including mid-job withdrawal); enquiry creation rejects without `lawyer_contact`.
- Injection: SQLi fixtures on every string parameter; XSS payloads stored and rendered (frontend escape tests); prompt-injection document fixtures (§27.5).
- OAuth: forged `state`, reused code, wrong redirect URI, revoked-token flows.
- Webhooks: forged signature, replayed payment, out-of-order events.

### 27.4 API contract tests

- OpenAPI spec is the contract: generated client must compile; response schemas validated (schemathesis-style fuzzing on staging); breaking-change diff gate in CI.
- Idempotency: replayed `Idempotency-Key` returns identical results (payments, cases, enquiries).

### 27.5 AI evaluation gate [cross-ref §14]

- **Golden set:** 50 queries × 4 languages (en, ta, hi, fr) over a fixed fixture corpus (motor-accident case, family case, labour case, contract dispute) — each query has expected facts, expected citations, and a "must-not-hallucinate" assertion list.
- **Pass thresholds (gate for Phase 4 completion):** fact-recall ≥ 90 %; citation-validity 100 % (any unresolvable citation = fail); hallucinated-fact rate = 0 on the must-not list; refusal-correctness (asks for missing info rather than inventing) ≥ 95 %.
- **Tamil OCR benchmark:** ≥ 90 % character accuracy on the Tamil scanned-document corpus (PaddleOCR primary; Tesseract fallback measured; if both fail → commercial OCR for Tamil only, costed in §29).
- **Nightly traceability audit** (§14.7): every stored fact/summary citation re-resolved against the source document; drift = alert.
- Eval runs in CI on model-profile changes (prompt, model, or temperature) — a model swap without a passing eval is a failed build.

### 27.6 Load & performance (k6)

- Scenarios at 10× expected launch load: registration burst, lawyer-search concurrency (geo queries), chat concurrency (SSE), upload-credential minting, webhook storm.
- Targets: API p95 < 500 ms (non-AI); search p95 < 300 ms; chat first-token < 10 s; no queue starvation (job start < 60 s at peak).
- DB: slow-query log reviewed per scenario; index coverage verified (EXPLAIN fixtures in tests).

### 27.7 Operational drills [cross-ref §23.8]

Quarterly, scripted, results recorded:

1. **Restore drill:** fresh VPS → restore latest backup → serve → < 4 h (RTO).
2. **Rollback drill:** deploy a canary-bad release → rollback in < 10 min.
3. **Zero-storage audit:** assert (a) no document bytes exist on any platform disk outside tmpfs (which is empty at rest); (b) MySQL contains no BLOB document payloads; (c) temp-store report PDFs expired per lifecycle. Scripted (`infra/scripts/zero-storage-audit.sh`), run in CI weekly + quarterly deep.
4. **Secrets rotation drill:** rotate the envelope master key; verify old tokens still decrypt (wrapped-key migration) and new connections use the new key.
5. **Drive revocation drill:** simulate Google-side revocation; verify reconnect banner, no data loss, clean re-auth.

### 27.8 E2E (Playwright)

- Journeys: citizen full path (register→case→docs→AI→pay→report→find lawyer→connect); lawyer path (register→profile→premium→enquiry respond); admin path (verify lawyer, refund premium, edit category); consent withdrawal mid-flow; mobile viewport pass (Tamil UI).
- Run on staging against the synthetic dataset; nightly + on every main merge.

### 27.9 Quality gates summary

| Gate | Blocks |
|------|--------|
| CI green (lint/types/unit/integration/contract) | Merge to main |
| E2E + security suite green | Staging deploy |
| Eval gate (§27.5) | Any model/prompt change |
| Load targets (§27.6) | Phase 7 launch |
| Drills (§27.7) | Launch + quarterly |

---

## 28. Risks & Mitigation

| # | Risk | Likelihood | Impact | Mitigation | Owner |
|---|------|-----------|--------|------------|-------|
| R-1 | **Model capacity/latency/cost** — the licensed endpoint (Qwen3.8-27B-NVFP4 on gx10-01) or commercial API under-delivers at peak; cost exceeds the ~₹100/client anchor | Medium-High | High (product core) | `ModelProvider` abstraction (swap without rewrite); queue + backpressure; per-case cost accounting + alerts (§14.11); negotiate capacity in Phase 0 (O-1); fallback profile (cheaper model for chat, strong model for extraction) | Tech lead |
| R-2 | Model license/terms restrict the use case or the endpoint disappears | Low-Medium | High | Contract review in Phase 0; dual-profile config; self-host fallback path documented | Founder + counsel |
| R-3 | **Tamil OCR quality** below the 90 % gate | Medium | High (Tamil is a launch market) | Dual engine (PaddleOCR + Tesseract) + benchmark gate (§27.5); commercial OCR fallback for Tamil only (costed); human-review workflow (`needs_review`) as product feature, not failure | AI engineer |
| R-4 | **DPDP scope** wider than assumed (e.g., France/GDPR at launch, or processor duties for Drive-derived data) | Medium | High | Architecture is GDPR-compatible by construction (§22.10); counsel confirmation in Phase 0 (O-6); consent ledger + deletion + export already built | Counsel |
| R-5 | **Lawyer supply chicken-egg** — citizens find an empty directory | High at launch | Medium | Seed Chennai manually (target: 30–50 verified lawyers pre-launch, ~3/city per business plan); Premium incentives; honest empty states; referral loop (citizen→lawyer→word of mouth) | Founder |
| R-6 | **Premium conversion** lower than projected | Medium | Medium (revenue, not viability) | Honest labeling builds trust long-term; A/B weights/placement (§13.6); legacy copper/silver/gold variant (B-5) as later monetization lever | Product |
| R-7 | **Prompt injection** via malicious documents | Medium | Medium-High | 7-layer defense (§14.7): untrusted-input framing, minimal context, output screening, citation gate, nightly audit; injection suite in CI (§27.3/27.5) | AI engineer |
| R-8 | **Webhook/payment reliability** — missed webhooks, double charges | Low-Medium | High (trust) | Signature verification, idempotent grants, reconciliation job, manual requeue surface (§21.13/21.17); DB is source of truth | Backend lead |
| R-9 | **Single-VPS SPOF** — hardware failure | Low | High (availability) | Accepted at launch scale; hourly backups + offsite, 4-h rebuild DR (§23.8), quarterly restore drill; Cloudflare absorbs edge; queue buffering absorbs brief API outage | Ops |
| R-10 | **Drive API changes / quota policy shifts** | Low-Medium | Medium | Thin `DriveClient` wrapper; quota monitoring + batching (§9.7); Google API deprecation watch; folder-scoped design minimizes blast radius | Backend lead |
| R-11 | **Scope creep** (playbooks, features, firm stage) | High | Medium | Phase gates (§26.2); [L]/[E]/[F]/[O] tiering (§8.10); anything not in a phase's completion criteria is out of scope until re-approved | Founder |
| R-12 | **Key-person / small-team risk** | Medium | Medium | ADRs + runbooks in `docs/`; CI enforces conventions; pair on critical modules (payments, AI, Drive) | Founder |
| R-13 | **Data-quality drift** (gazetteer pins, court registry) | Medium | Medium | Admin modules A7/A8; search-quality monitoring (click-through on recommendations); import validation | Ops |
| R-14 | **Report-PDF temp-store leakage** (a PDF outliving its 24 h) | Low | High (privacy) | Lifecycle-enforced bucket; zero-storage audit asserts expiry (§27.7); signed URLs only | Ops |

**Top-3 to watch:** R-1 (model), R-3 (Tamil OCR), R-5 (lawyer supply) — each has a gate in the roadmap that forces a decision rather than a drift.

---

## 29. Cost Considerations (launch, monthly, indicative)

Assumptions: single VPS, self-hosted MySQL/Redis, licensed model endpoint, Razorpay, Chennai launch. Figures are planning anchors, not quotes [PROPOSED].

| Line | Basis | Monthly estimate |
|------|-------|------------------|
| VPS (8 vCPU / 32 GB / 200 GB NVMe, IN region) | 1 × production VM | ₹15,000–25,000 |
| MySQL / Redis | Self-hosted on the VPS | ₹0 (included) |
| Model endpoint | Licensed endpoint (B-7); per-use anchor ~₹100/client (extraction + chat + summaries per active case) | Scales with usage: 100 clients ≈ ₹10,000; 500 ≈ ₹50,000 |
| OCR (Tamil fallback, commercial if needed) | Only if local engines miss the 90 % gate | ₹0–15,000 |
| STT (audio/video transcripts) | Per-minute commercial rate, usage-based | ₹0–10,000 early |
| Razorpay | ~2 % + GST per successful transaction | Scales with revenue (e.g., ₹50k revenue ≈ ₹1,000–1,200) |
| Email (transactional) | SES-class, ~₹2–5/1,000 | < ₹1,000 |
| Domains + Cloudflare | nyaya/legallib domains + Pro tier | ₹5,000–10,000 |
| Monitoring (Sentry/prometheus) | Self-hosted on VPS / Sentry free tier | ₹0–5,000 |
| Misc (certificates, backups offsite storage) | Restic target bucket | ₹1,000–3,000 |

**Fixed-cost floor:** roughly **₹25,000–45,000/month** before usage-based lines.

**Break-even cross-check:** the README's model (consumer pricing B-4: ₹999–3,999 per report + ₹499 senior review; average revenue per paying client well above ₹1,000) implies break-even around **~376–389 paying clients/month** at the fixed-cost floor — consistent with the business plan's conservative ramp. The lawyer-premium line (₹2,000–9,000 plans, B-5 legacy variant as later variant) adds upside that the README's consumer-only math excludes.

**Cost controls built into the architecture:**
- Zero-storage ⇒ no object-storage bill for originals (the biggest structural saving vs competitor architectures).
- Per-case cost accounting (`usage_ledger`, `ai_calls`) + anomaly alerting ⇒ model spend is visible per client, enabling the ~₹100/client anchor to be enforced, not assumed.
- Redis caching (recommendations 5 min, categories/courts) cuts DB and compute load.
- Queue backpressure prevents model-call storms (burst traffic waits in queue instead of burning tokens).
- Self-hosted infra (MySQL/Redis/monitoring) keeps the fixed floor low; the first paid infra upgrade is a read replica, triggered by measurement (§23.10), not guesswork.

**What would change the math:** commercial model API at list prices (could 3–5× the model line — the licensed endpoint is the key cost decision, O-1); France launch (adds Stripe + EU hosting considerations, later); firm segment (firm-owned storage shifts storage cost to firms).

---

## 30. Final Technical Recommendations & Approval Gates

### 30.1 The six load-bearing decisions (recap)

| # | Decision | Why it loads |
|---|----------|--------------|
| D-1 | Modular monolith (one FastAPI service, strict module boundaries) | Keeps launch simple while making the Phase-8 firm division a segment, not a rewrite |
| D-2 | MySQL 8.4 + FULLTEXT at launch; vector leg deferred behind `RetrievalStore` benchmark | Avoids pgvector/Postgres coupling the Master Request rejects; retrieval quality is measurable before commitment |
| D-3 | Zero-storage: originals stay in the user's Drive; platform stores references + derived data | The privacy moat, the DPDP posture, and the cost structure all hinge on this |
| D-4 | Celery + Redis queues with MySQL job mirror (`ai_jobs`) | Durable, observable, requeue-able AI processing without a microservice |
| D-5 | Consent as a first-class append-only ledger, enforced at API edge *and* in workers | DPDP compliance is a runtime property, not a legal document |
| D-6 | Synthetic data in dev; raw prod PII never in dev (anonymized snapshot gated off) | Development speed without importing production's privacy obligations |

### 30.2 What this document commits to

1. **30 sections, 11 diagrams** — complete as specified by the Master Request.
2. **~58 launch tables** with a release-tier matrix ([L]/[E]/[F]/[O]) — no speculative schema.
3. **19 citizen + 12 lawyer + 13 admin modules** — 1:1 with the Master Request's module lists.
4. **15 API groups** with conventions, examples, error catalogue, and consistency rules.
5. **DPDP-by-construction** (consent, minimization, retention, rights, breach path) with the residual scope question (O-6) explicitly flagged for counsel.
6. **A phased roadmap (0→8)** with gates, a critical path, and parallelization — launch in ~16–18 weeks from approval.
7. **Testable everything:** eval gates, isolation suites, drills, and a zero-storage audit that turns the privacy promise into a CI assertion.

### 30.3 Open questions requiring owner decisions (O-1…O-12)

| # | Question | Needed by | Default if unanswered |
|---|----------|-----------|----------------------|
| O-1 | Model endpoint: confirm licensed endpoint capacity/terms, or commercial API? | Phase 0 | Build against OpenAI-compatible contract; dual profile |
| O-2 | Brand/domain finalization (NYAYALIB vs LEGALLIB vs junior) | Phase 1 | Placeholder domains in config |
| O-3 | Premium lawyer pricing (launch plans) | Phase 5 | Carry B-5 legacy tiers as placeholder |
| O-4 | Extracted-text retention default (until deletion vs fixed term) | Phase 4 | Until account deletion (admin-configurable) |
| O-5 | Lawyer case-access scope at launch (contact-only vs shared view) | Phase 5 | Contact-only (enquiry excerpt) |
| O-6 | DPDP scope confirmation (IN only at launch? FR/GDRL later?) | Phase 0 | IN-only; architecture already GDPR-compatible |
| O-7 | Bar verification: manual-only at launch? | Phase 5 | Yes, manual with SLA |
| O-8 | French-language parity at launch (FR content vs EN/TA only) | Phase 3 | EN + TA at launch; FR content-ready |
| O-9 | Direct-to-Drive upload vs platform-relayed upload | Phase 2 | Direct-to-Drive (folder-scoped credential) |
| O-10 | Notification channels beyond in-app + email (SMS/WhatsApp?) | Phase 6 | In-app + email only |
| O-11 | Read-replica trigger threshold | Phase 7 | Sustained read p95 > 200 ms for 1 week |
| O-12 | Admin MFA: TOTP mandatory (assumed) — confirm no second factor preference | Phase 1 | TOTP mandatory |

### 30.4 Approval gates (what the owner signs off on, in order)

1. **Gate 0 — Architecture approval:** this document (sections, stack, schema, phases) as the controlling blueprint.
2. **Gate 1 — Phase-0 answers:** O-1, O-6 (and O-2/O-12) decided; vendors contracted.
3. **Gate 2 — Phase-4 eval gate:** golden-set + Tamil OCR thresholds met before AI ships to users.
4. **Gate 3 — Security & DPDP:** §22.13 checklist closed; counsel sign-off on T&C + privacy policy.
5. **Gate 4 — Launch:** Phase-7 completion criteria (drills, load, SLOs) met.
6. **Gate 5 — Phase-8 entry:** §24.8 criteria met before any firm work starts.

### 30.5 Closing statement

This blueprint is deliberately conservative in the places that matter: it assumes nothing about the model endpoint, nothing about Drive's future, and nothing about regulatory scope beyond what counsel confirms — and it is aggressive exactly where the product lives: traceable AI, honest lawyer discovery, and a privacy architecture (zero-storage, consent ledger, auditable deletion) that competitors with object-storage backends cannot copy without re-architecting. Every major choice is recorded as a decision with its alternatives and trade-offs, every open question is numbered and owned, and every phase ends in a testable gate.

**Status: awaiting owner approval. No implementation has been started, and none will begin until Gate 0 is signed.**

---

## 31. Final Architecture Review Findings

This section records the outcome of the final review pass (Edition 2, 2026-12-30) against the five mandated review areas (A–E) and the thirteen mandated document requirements. Every finding is classified: **properly designed** · **incomplete** · **contradictory** · **assumed without confirmation** · **technically risky** · **missing for implementation**. Corrections applied in this edition are listed at the end; unresolved items are carried into the decision register (§35).

### 31.1 Review scope

- All 30 sections of Edition 1 re-read in full; cross-references re-verified (§9.5, §12.4, §13.4, §14.7, §14.10, §15.3, §20.5, §22.6–22.13, §23.5–23.9, §24.6, §25.4, §27.5, §27.7 — all resolve).
- Schema (§8) audited table-by-table against the module catalogs (§16–18) and the API groups (§21) — the full mapping is now §33.
- The Master Request's case-number convention (`91-SS-D-YYMMDD-CCCC-NAME`) validated component-by-component — full treatment in §32.
- Drive zero-storage architecture (§9) stress-tested against the nine-step processing lifecycle and a threat model — §34.
- Every open question and assumption re-examined; a formal decision register with the mandated nine columns is now §35.

### 31.2 Area A — Standardised case number

| Finding | Classification | Detail |
|---------|----------------|--------|
| No case-number generation mechanism existed in Edition 1 (only a generic `logical_code`) | **Missing** | Added `case_number_sequences` (§8.2.12), full generation spec (§32), and concurrency-safe allocation inside the case-creation TXN. |
| The request's own spec is internally inconsistent: the pattern shows `D` (one division character) but the example uses `CIV` (three) | **Contradictory** | Not resolved by assumption. Carried as decision **CD-2** (§35). The schema supports both (`division_code VARCHAR(3)`); the recommendation is 3-letter codes (`CIV`/`CRI`). |
| Meaning/permanence of the `91` prefix unspecified | **Assumed without confirmation** | Carried as **CD-1**. Treated as a fixed, founder-owned constant; the generator reads it from `system_settings` so a change is a config change, not a code change — but no change is made without approval. |
| Date timezone (IST vs UTC) unspecified | **Assumed without confirmation** | Carried as **CD-3**; recommendation IST (Asia/Calcutta) calendar day. |
| Sequence scope (global vs per state/division) unspecified | **Assumed without confirmation** | Carried as **CD-4**; recommendation per (day × state × division), matching the `case_number_sequences` composite key. |
| Simultaneous creation, 9999 overflow, failed/cancelled creation | **Incomplete** (now closed) | §32.9 (row-lock allocation, unique-index final guard), §32.7 (overflow → `case.sequence_exhausted`), §32.10 (same-TXN rollback ⇒ no gaps, no orphans). |
| Mutability of the case number | **Missing** (now closed) | §32.11: **never mutable** — no API path, no UPDATE statement in the service layer, lint-enforced; display title remains freely editable. |
| Drive folder naming | **Incomplete** (now closed) | §9.4 corrected; folder name = case number exactly (max 62 chars ≪ Drive's 255 limit); §32.12 workflow. |
| Display-name changes | **Missing** (now closed) | §32.11: title edits never touch the number or the folder. |
| API/dashboard/search/report exposure | **Missing** (now closed) | §32.13: `case_number` in every case payload, cursor-searchable, report header, dashboard card. |

### 31.3 Area B — Complete MySQL schema

| Finding | Classification | Detail |
|---------|----------------|--------|
| ~58 launch tables across 8 domains, each with purpose/columns/PK/FK/unique/indexes/example | **Properly designed** | Retained; re-audited below. |
| Sequence allocation for the case number had no table | **Missing** (corrected) | `case_number_sequences` added (§8.2.12). |
| Status transitions were only implied by `cases.status_id` | **Incomplete** (corrected) | `case_status_history` added (§8.2.13) — append-only, queryable. |
| "Questions and pending actions" (mandated by the request's AI-memory module list) had no table | **Missing** (corrected) | `case_pending_actions` added (§8.4.19). |
| Refunds existed only as inline fields on `payments` | **Incomplete / risky** (corrected) | `refunds` table added (§8.7.6) supporting multiple partial refunds per payment with gateway idempotency; inline fields remain as denormalized totals. |
| Alternative login identities (phone/social) had no reserved structure | **Missing** (corrected) | `auth_identities` reserved as [E] (§8.1.8) — not built at launch. |
| Foreign-key coverage | **Verified** | Every relationship in §8.9 has a corresponding FK or documented natural-key relation; no orphan tables; no table without an owning workflow (checked against §33). |
| Redundancy | **Verified** | Denormalization is deliberate and bounded: `cases.state_code/division_code/case_seq/name_slug` (immutable number components — never updated), `payments.refund_amount/refunded_at` (totals mirrored from `refunds`), `drive_folders.slot_code`. Each has a sync rule in its section. |
| Currency precision | **Verified** | All money columns `DECIMAL(10,2)` (INR/FRF have no sub-cent units in this product); `usage_ledger.cost_units DECIMAL(10,4)` for model units — intentional. |
| Timezone consistency | **Verified** | All timestamps `DATETIME(3)` stored **UTC**; IST rendering happens at the API/edge layer; the one exception is `case_number_sequences.seq_date`, which is an *IST calendar day* by definition of the case number (CD-3). |
| JSON columns | **Verified** | Only where semi-structured by nature: `fact_sources`, `completed_steps`, `source_fact_ids`, `extracted_metadata.payload`, `ai_calls.request_summary`. No JSON hiding relational data. |
| Deletion & retention | **Verified** | Hard-delete cascades defined per domain; `users`/`cases`/`lawyers` soft-delete via `deleted_at`; financial records survive as PII-redacted holds (§22.7). |
| Race conditions | **Verified** | Enumerated: case-number sequence (§32.9), payment webhook (§21.7 idempotency), consent withdrawal vs in-flight jobs (§22.5), subscription activation (§12.4 state machine), folder bootstrap (§9.3 idempotent job). |
| Tenant isolation for future firms | **Verified** | Firm tables are additive [F] (§24.2); citizen tables gain no firm columns; `storage_adapter` + role/segment extension is the isolation boundary (§24.1). |

### 31.4 Area C — API-to-database consistency

The full endpoint-by-endpoint matrix (HTTP method, path, purpose, auth, roles, request, validation, response, tables read, tables written, TXN, Redis, Drive, errors, audit) is now **§33**. Findings:

| Finding | Classification | Detail |
|---------|----------------|--------|
| Case-create response exposed the old `code` field | **Contradictory** (corrected) | §21.3 now returns `case_number`; the number is generated server-side inside the TXN (§32.8). |
| Case creation + Drive folder bootstrap partial failure | **Risky** (now closed) | §33 check 5: case row commits first; folder bootstrap is an idempotent job keyed on `(case_id, slot_code)`; a failed bootstrap leaves `drive_folders.status='pending'` and retries — the case is never half-created. |
| Payment callback idempotency | **Verified** | `payments.gateway_event_id` unique; webhook handler is a pure upsert; re-delivery is a no-op (§21.7, §33 check 6). |
| AI job recovery | **Verified** | `ai_jobs` state machine with `attempt_count`, `last_error`, retry classification (retryable vs fatal); beat re-queues stuck `running` jobs older than the lease (§14.9, §33 check 7). |
| Permissions enforced only in React? | **Verified** | Every owner-scoped endpoint re-checks ownership in the service layer; the negative isolation suite (§27.3) asserts 404 for cross-user access per endpoint (§33 check 8). |
| Pagination/filtering/search | **Verified** | Cursor pagination everywhere (§21.0); case search = `case_number` prefix + title FULLTEXT [E] + category/status filters (§33 check 9). |
| Endpoints referencing nonexistent tables/columns | **None found** after the Edition-2 corrections | §33 was built by re-deriving each endpoint from the schema, not from memory. |

### 31.5 Area D — Google Drive zero-storage

| Finding | Classification | Detail |
|---------|----------------|--------|
| OAuth design, minimal scopes (`drive.file` default, opt-in `drive.readonly`, full `drive` explicitly rejected), envelope-encrypted tokens, refresh/revocation, folder tree, ID-anchoring | **Properly designed** | §9 retained; re-validated against the nine-step lifecycle. |
| Nine-step temporary-processing lifecycle (authorise → folder → upload → MySQL metadata → retrieve → OCR/extract → AI → persist → discard) | **Incomplete** (now closed) | Fully specified in §34.3 with per-step owners, failure behavior, and the four data classes (original / temporary extracted text / AI outputs / persistent memory) with retention, deletion, access control, audit. |
| Threat analysis | **Missing** (now closed) | §34.2 threat table (token theft, scope creep, quota exhaustion, folder deletion, sync races, webhook-less failure detection, backup leakage of tokens). |
| Failure-recovery workflow | **Missing** (now closed) | §34.4: network/API failure, token refresh storm, Drive outage during upload, folder deleted by user, quota exceeded — each with detection, user-visible state, and recovery path. |
| Direct-to-Drive vs backend-mediated upload | **Assumed** (now explicit) | §34.5: default direct-to-Drive (zero bytes on our infra); backend-mediated only for (a) files the user imports from outside the app tree under `drive.readonly`, (b) server-generated exports (reports/summaries) which are *derived* data, not originals. O-9 remains the founder's final call. |

### 31.6 Area E — Unresolved founder decisions

All unresolved decisions are consolidated in the formal register **§35** with the mandated nine columns. Summary: 5 new case-number decisions (**CD-1…CD-5**), the 12 prior open questions (**O-1…O-12**) re-expressed in the register format, and 5 additional decisions surfaced by this review (**CD-6…CD-10**: payment gateway, launch geography/languages, court taxonomy, premium-vs-recommended ranking, firm tenant/storage model). **Nothing in §35 is marked Confirmed without evidence of founder approval**; items previously labeled [CONFIRMED] (B-1…B-9) are founder-confirmed business facts and are listed for completeness, not for re-approval.

### 31.7 Corrections applied in Edition 2

| # | Location | Correction |
|---|----------|------------|
| 1 | Header + TOC | Edition-2 banner; entries 31–38 added. |
| 2 | §7.2 | Identifier strategy now names the standardized case number. |
| 3 | §8.1.8 | `auth_identities` [E] added. |
| 4 | §8.2.6 | `cases.logical_code VARCHAR(16)` replaced by `case_number VARCHAR(80)` + `state_code` + `division_code` + `case_seq` + `name_slug`; unique constraint and example updated. |
| 5 | §8.2.12–8.2.13 | `case_number_sequences`, `case_status_history` added. |
| 6 | §8.3.2 | `drive_folders.slot_code` widened to VARCHAR(80); examples use `<case_number>`. |
| 7 | §8.4.19 | `case_pending_actions` added. |
| 8 | §8.7.6 | `refunds` added. |
| 9 | §8.9 | ER diagram extended (5 new relations). |
| 10 | §8.10 | Release-tier matrix updated; total ~58 → ~62 launch tables. |
| 11 | §8.8.3 | Notification `link_ref` example updated. |
| 12 | §9.4 | Folder tree + rules 2–3 now use the case number. |
| 13 | §11 (court diagram) | Example case updated. |
| 14 | §15.2 | Persistent-case-memory diagram added (DIAGRAM 12). |
| 15 | §19 (dashboard spec) | Card field "logical code" → "case number". |
| 16 | §21.3 | Case-create response returns `case_number`; server-side generation noted. |
| 17 | §26 Phase 3 | Case-number generation + sequence allocation added to tasks; schema count 10 → 12 tables. |

**Residual risk register additions (none new):** the case-number work introduces no new risk class — sequence exhaustion is operationally unreachable at launch volume (CD-4 sizing), and the immutable-number rule is enforced in code, not convention.

---

## 32. Standardized Case Number — Implementation Specification

This section is the authoritative implementation spec for the case number `91-SS-D-YYMMDD-CCCC-NAME` (example: `91-TN-CIV-261230-0001-PROPERTY-DISPUTE`). It answers all twelve mandated verification points. Items the request leaves open are **not assumed** — they are decisions CD-1…CD-5 in §35, each with a recommendation that the implementation can proceed on *if confirmed at Gate 1*.

### 32.1 Format & components

| Position | Component | Width | Source | Notes |
|----------|-----------|-------|--------|-------|
| 1–2 | Prefix | 2 | `system_settings.case_number_prefix` (default `91`) | Meaning/permanence = **CD-1**. Fixed at launch; changing it later affects no existing rows (numbers are immutable) but is a founder decision either way. |
| 3 | Separator | 1 | constant `-` | |
| 4–5 | State code `SS` | 2 | `states.code` (ISO-3166-2 style, e.g. `TN`, `KA`, `DL`) | Validated against the gazetteer at creation. |
| 6 | Separator | 1 | `-` | |
| 7–9 | Division code `D` | 3 (recommended) | `case_divisions.code` — `CIV`, `CRI` at launch | Width/values = **CD-2** (request shows 1 char, example shows 3). Schema `VARCHAR(3)` accommodates both. |
| 10 | Separator | 1 | `-` | |
| 11–16 | Date `YYMMDD` | 6 | case-creation date, **IST** calendar day (CD-3) | e.g. `261230` = 30 Dec 2026. |
| 17 | Separator | 1 | `-` | |
| 18–21 | Sequence `CCCC` | 4 | `case_number_sequences.last_seq + 1`, 0001–9999 | Scope = **CD-4** (recommended: per day × state × division). |
| 22 | Separator | 1 | `-` | |
| 23–62 | Name `NAME` | ≤ 40 | normalized from the user's case title (§32.6) | Slug: uppercase alphanumerics + single hyphens. |

**Maximum length: 62 characters** → `cases.case_number VARCHAR(80)` (headroom for a future 4-letter division code without migration).

### 32.2 State & division code selection and validation (point 2)

- **State:** the citizen selects their home state during case creation (from `states`, seeded for all Indian states; FR market uses the same table with `country='FR'` rows later). Backend validates `state_code ∈ states.code AND country='IN'` (launch). The state is part of the *number*, so it is fixed at creation — changing the profile's home state later does not change it.
- **Division:** the citizen picks a division (Civil/Criminal at launch) as the first wizard step; the category must belong to that division (`case_category_divisions`), else `422 category_division_mismatch`. The division code written into the number is `case_divisions.code` (`CIV`/`CRI`), not the free-form request value.
- Both codes are stored redundantly on `cases` (`state_code`, `division_code`) so the number can be re-derived/validated without joining — and so a future gazetteer rename cannot corrupt existing numbers.

### 32.3 Daily date — IST or UTC (point 4)

**Recommendation (CD-3): IST (Asia/Calcutta) calendar day.** Rationale: the product's users, courts, and the "daily chronological" intent are all IST-bound; a UTC date would shift the sequence day at 05:30 local, splitting one local day across two sequence days. Implementation: `seq_date = (now_utc + 5h30m).date()` computed in the service layer (never `NOW()` in SQL, to keep the TZ rule in one place). The value is stored as `DATE` — it is *defined* as an IST day, regardless of server TZ.

### 32.4 Sequence scope (point 3)

**Recommendation (CD-4): per (day × state × division).** Rationale: (a) the number already encodes state and division, so a global sequence would waste 99% of its range in every state; (b) per-scope counters keep `last_seq` small and the overflow (§32.7) practically unreachable; (c) it matches the `case_number_sequences` composite key `(seq_date, state_code, division_code)`. A global daily sequence is the fallback if the founder prefers one national counter — the table shape changes only in its PK.

### 32.5 Generation algorithm (point 1)

```
generate_case_number(ctx, user, state_code, division_code, title, now_utc):
    # ---- preconditions (outside TXN) ----
    require consent 'account_and_data' active            # else 409 consent.required
    require state_code  in states(code, country='IN')    # else 422 invalid_state
    require division_code in case_divisions(active)      # else 422 invalid_division
    require category in case_category_divisions(division)# else 422 category_division_mismatch
    slug = normalize_name(title)                         # §32.6; else 422 invalid_name
    seq_date = ist_calendar_day(now_utc)                 # §32.3

    # ---- allocation + insert (one TXN, REPEATABLE READ) ----
    BEGIN
      seq = allocate_sequence(seq_date, state_code, division_code)   # §32.9
      if seq > 9999: ROLLBACK; raise case.sequence_exhausted        # §32.7
      number = f"{prefix}-{state_code}-{division_code}-{seq_date:%y%m%d}-{seq:04d}-{slug}"
      assert len(number) <= 80                                    # invariant, §32.1
      INSERT INTO cases (case_number, state_code, division_code, case_seq,
                         name_slug, user_id, title, status_id=draft, ...)
      INSERT INTO case_events (case_id, type='case.created', ...)
      COMMIT
    # ---- post-commit (never blocks the response) ----
    enqueue drive.bootstrap_tree(case_id)          # §32.12
    enqueue case.playbook_init(case_id)
    return number
```

### 32.6 Name normalisation (point 11 input; rules = CD-5)

1. Take the user's title (≤ 200 chars, free text).
2. Unicode-normalise (NFKD), strip diacritics; transliterate non-Latin scripts (Tamil/Telugu/French) to ASCII.
3. Replace every non-alphanumeric run with a single `-`; trim leading/trailing `-`.
4. Uppercase.
5. If > 40 chars: cut at the last hyphen within 37 chars, append `-` + 3 hex chars of SHA-256(title) → always ≤ 40, deterministic for the same title.
6. Reject if the result is empty (e.g. title was all punctuation) → `422 invalid_name`.

Examples: `Property Dispute!` → `PROPERTY-DISPUTE`; `மனை உரிமை மோதல்` → `MANAI-URIMAEMOTHAL` (transliterated); `Rent deposit refund — landlord refusing (T. Nagar)` → `RENT-DEPOSIT-REFUND-LANDLORD-REFUSING-T-NAGAR` → truncated `RENT-DEPOSIT-REFUND-LANDLORD-REFUSING-…-A3F`.

**The slug is a snapshot:** later title edits never recompute it (§32.11).

### 32.7 Sequence exhaustion at 9999 (point 7)

The 10,000th case in one (day, state, division) raises `case.sequence_exhausted` (HTTP 409) with an ops alert. At launch volume (Chennai-first, thousands of cases *total* in year one) this is unreachable; the guard exists so the failure mode is loud, not silent (no wrap-around to `0000`, no 5-digit overflow that would break the format). If it ever fires, the remediation is a format decision (CD-2 width), not a hotfix.

### 32.8 Simultaneous creation (point 5)

Two users (or one user, two tabs) creating cases in the same scope at the same instant: both TXNs call `allocate_sequence`; InnoDB serializes them on the `case_number_sequences` row (see §32.9). Each gets a distinct `last_seq + 1`; both commits succeed; numbers differ in `CCCC`. No application-level locking, no queue, no Redis involvement — the row lock *is* the concurrency control, and it is held for microseconds (one atomic statement).

### 32.9 MySQL uniqueness & transaction safety (point 6)

**Allocation statement (atomic, no read-then-write race):**

```sql
INSERT INTO case_number_sequences (seq_date, state_code, division_code, last_seq)
VALUES (:d, :s, :dv, 0)
ON DUPLICATE KEY UPDATE last_seq = LAST_INSERT_ID(last_seq + 1);
-- last_insert_id() now returns the allocated sequence
```

- The composite PK `(seq_date, state_code, division_code)` makes the upsert target a single row; the `LAST_INSERT_ID(expr)` trick returns the post-increment value to the allocating session without a second read.
- **Alternative (equally valid, chosen only if the team prefers explicit locks):** `SELECT last_seq FROM case_number_sequences WHERE … FOR UPDATE` inside the TXN, then `UPDATE … SET last_seq = last_seq + 1`. The upsert form is preferred: one statement, no gap between read and write, no deadlock surface beyond the single row.
- **Final guard:** `UNIQUE (case_number)` on `cases`. If any bug ever produced a duplicate, the INSERT fails and the whole TXN rolls back — a duplicate case number can never exist, by constraint, not by convention.
- **Isolation:** the case-creation TXN runs at the default REPEATABLE READ; the sequence row is the only read-modify-write, and it is serialized by its own lock. No phantom issues (we never range-scan the sequence table).

### 32.10 Failed or cancelled creation (point 8)

- **Inside the TXN** (validation failure, constraint violation, crash): everything rolls back — including the sequence increment, because it happened in the same TXN. **No gaps, no orphan numbers.** The next creation reuses the same `CCCC`.
- **After COMMIT** (bootstrap job fails, user abandons the wizard): the case row stands (status `draft`); the number is consumed. Abandoned drafts are pruned by a beat job (30 days in `draft` with no documents → `archived`), but **the number is never recycled** — recycling would break the immutability guarantee and any external references (Drive folder, reports, notifications).
- **Cancelled payment / cancelled enquiry** never touches the case number (different domains).

### 32.11 Mutability (points 9 & 11)

- **The case number is never changed. Ever.** There is no API endpoint, no admin action, no migration path that updates `cases.case_number`. Enforcement: (a) the service layer exposes no setter; (b) a lint rule forbids `UPDATE cases SET case_number`; (c) an integration test asserts the number is byte-identical after a full title edit + status walk + admin intervention.
- **Display name (`cases.title`) is freely editable** at any time via `PATCH /cases/{id}` — it is a display field only. The Drive folder is **not** renamed (it was named by the number, which doesn't change); the dashboard card shows the new title next to the unchanged number.
- The `name_slug` component is likewise frozen (it is part of the number).

### 32.12 Google Drive folder naming workflow (point 10)

1. Case TXN commits with `case_number` (e.g. `91-TN-CIV-261230-0001-RENT-REFUND`).
2. Job `drive.bootstrap_tree(case_id)` runs (idempotent, keyed `(case_id, slot_code)`):
   - ensures `10_Cases/` exists (from the connect-time tree);
   - creates the case folder **named exactly `case_number`** via `folders.create` (no body);
   - creates the eight slot subfolders (§9.4 template);
   - writes `drive_folders` rows (`drive_id`, `slot_code='10_cases.<case_number>'`, status `created`).
3. Name safety: the number contains only `[A-Z0-9-]` — no characters that need escaping in Drive; length ≤ 62 ≪ 255 limit.
4. Failure handling: job retries with exponential backoff (5×); on persistent failure `drive_folders.status='pending'` stays, the case dashboard shows "folder preparation in progress", and document uploads for that case are queued (not lost) until the tree exists. The case itself is fully usable for metadata work in the meantime.
5. The user may rename the folder in Drive (harmless — identity is `drive_id`); the app never renames it back.

### 32.13 Exposure in APIs, dashboards, search, reports (point 12)

| Surface | Behavior |
|---------|----------|
| API | Every case payload includes `case_number` (plus the decomposed fields `state_code`, `division_code`, `case_seq`, `name_slug` for clients that want them). `POST /cases` response returns it as the primary identifier (§21.3). Route params use the surrogate `id` internally; `case_number` is accepted as an alternate lookup in `GET /cases/{case_number_or_id}` for human-friendly deep links. |
| Dashboard | Case card shows the number (monospace, secondary line) + title (primary). "Continue where you left off" card uses the title. |
| Search | `GET /cases?q=` matches `case_number` prefix/exact first (cheap, indexed), then title FULLTEXT [E]; results show both. |
| Reports | Report header block: case number, title, owner, category, court, generation timestamp. Exported PDFs carry the number on every page footer (traceability). |
| Notifications | `link_ref` deep links use `case:<case_number>` (§8.8.3). |
| Lawyer side | Enquiry excerpts show the case number (lawyers see it; they never see the owner's internal id). |
| Admin | Audit logs and the case explorer index by `case_number`; the admin search box tries number-first. |

### 32.14 Test scenarios (mandatory suite)

| # | Scenario | Assertion |
|---|----------|-----------|
| T1 | First case of the day, TN/CIV | number = `91-TN-CIV-<todayIST>-0001-<SLUG>` |
| T2 | Second case same day/state/division | `CCCC` = `0002`; no other component changes |
| T3 | Same day, different state (KA) | independent sequence: `91-KA-CIV-…-0001-…` |
| T4 | Same day, different division (CRI) | independent sequence |
| T5 | 10 concurrent creations, same scope | 10 unique numbers, `CCCC` ⊆ {0001…0010}, zero `ER_DUP_ENTRY` |
| T6 | Crash injected after `allocate_sequence`, before COMMIT | rollback; next case reuses the same `CCCC` (no gap) |
| T7 | Title with Tamil + punctuation + >60 chars | slug ≤ 40, deterministic, `[A-Z0-9-]` only; number length ≤ 62 |
| T8 | Title all punctuation | `422 invalid_name`, no sequence consumed |
| T9 | 9999 reached (seeded `last_seq=9999`) | `409 case.sequence_exhausted` + alert; no `0000` issued |
| T10 | Duplicate `case_number` forced via raw SQL | `UNIQUE` violation; row absent |
| T11 | Full title edit + status walk + admin reopen | `case_number` byte-identical; `title` updated; Drive folder untouched |
| T12 | IST boundary: 00:00:29 IST (=18:30:29 UTC prev day) | `seq_date` = the IST day, not the UTC day |
| T13 | Bootstrap job fails 5× then Drive recovers | folder appears, named exactly `case_number`; uploads that queued during the outage process in order |
| T14 | Deep link `GET /cases/91-TN-CIV-261230-0001-RENT-REFUND` | resolves to the case; owner sees 200, other user sees 404 |
| T15 | Abandoned draft pruned after 30 days | case archived; number never reissued to a new case |

**Definition of done for §32:** T1–T15 green in CI (Testcontainers MySQL), the lint rule active, and the `case_number` field present in the OpenAPI contract.

---

## 33. API-to-Database Mapping Matrix

Mandatory cross-validation (review Area C): every endpoint in §21 re-derived **from the schema** (§8) — not from memory — with its reads, writes, transaction, Redis, Drive, error, and audit behavior. Legend: **R** = tables read, **W** = tables written, **TXN** = single-transaction boundary, **RD** = Redis usage, **DR** = Drive interaction, **A** = audit-logged. "—" = none.

### 33.1 Auth (group §21.1)

| Endpoint | Auth/Role | R | W | TXN | RD | DR | Errors | A |
|---|---|---|---|---|---|---|---|---|
| `POST /auth/register` | none | system_settings (T&C version) | users, user_profiles, user_consents, email_verifications, audit_logs | ✔ | rate-limit (IP+email) | — | 422 validation; 409 `auth.email_exists` | ✔ |
| `POST /auth/login` | none | users | user_sessions, audit_logs | ✔ | rate-limit; session cache | — | 401 `auth.invalid_credentials`; 423 `auth.locked` | ✔ |
| `POST /auth/logout` | user | user_sessions | user_sessions (del) | — | evict session | — | 404 | ✔ |
| `POST /auth/verify-email` | none | email_verifications, users | users (email_verified_at), email_verifications (del) | ✔ | — | — | 404 `auth.token_invalid` | ✔ |
| `POST /auth/password-reset` | none | users (existence only — no oracle) | email_verifications (kind=reset) | — | rate-limit | — | always 200 | ✔ |
| `POST /auth/password-reset/confirm` | none | email_verifications | users (password_hash), user_sessions (del all), email_verifications (del) | ✔ | — | — | 404 `auth.token_invalid` | ✔ |
| `POST /auth/change-password` | user | users | users, user_sessions (del others) | ✔ | — | — | 401 `auth.wrong_password` | ✔ |

### 33.2 User (group §21.2)

| Endpoint | Auth/Role | R | W | TXN | RD | DR | Errors | A |
|---|---|---|---|---|---|---|---|---|
| `GET /users/me` | user | users, user_profiles, user_consents | — | — | — | — | 404 | — |
| `PUT /users/me/profile` | user | states, cities, localities (validate) | user_profiles | ✔ | — | — | 422 `user.unknown_location` | ✔ |
| `GET /users/me/sessions` | user | user_sessions | — | — | — | — | — | — |
| `DELETE /users/me/sessions/{id}` | user | user_sessions | user_sessions (del) | — | evict | — | 404 | ✔ |
| `POST /users/me/sessions/logout-all` | user | — | user_sessions (del all) | — | flush user keys | — | — | ✔ |
| `GET /consents` | user | user_consents | — | — | — | — | — | — |
| `POST /consents/{purpose}/withdraw` | user | user_consents | user_consents (append row), audit_logs | ✔ | — | — | 404 `consent.unknown_purpose` | ✔ + enqueue consent-sweep |
| `POST /privacy/export` | user | — | ai_jobs (task=privacy_export) | — | — | export job reads Drive refs (metadata only) | 429 if export in flight | ✔ |
| `POST /privacy/delete-account` | user | users | deletion_requests, audit_logs | ✔ | — | — | 422 confirmation mismatch | ✔ |

### 33.3 Case (group §21.3)

| Endpoint | Auth/Role | R | W | TXN | RD | DR | Errors | A |
|---|---|---|---|---|---|---|---|---|
| `GET /cases` | user | cases, case_categories, case_statuses, case_playbook_state, case_pending_actions | — | — | — | — | — | — |
| `POST /cases` | user | case_divisions, case_categories, case_category_divisions, states, case_number_sequences, user_consents | case_number_sequences (alloc), cases, case_events, case_playbook_state, audit_logs | ✔ (§32.5) | — | enqueue `drive.bootstrap_tree` | 409 `consent.required`; 422 `category_division_mismatch`, `invalid_state`, `invalid_name`; 409 `case.sequence_exhausted` | ✔ |
| `GET /cases/{id}` | owner | cases, case_categories, case_subcategories, case_statuses, case_court_assignments, courts, case_participants, case_playbook_state, user_consents (snapshot) | — | — | — | — | 404 (cross-user → 404, not 403) | — |
| `PATCH /cases/{id}` | owner | cases | cases (title only — **never** case_number, §32.11), case_participants, case_events, audit_logs | ✔ | — | — | 422 | ✔ |
| `GET /cases/{id}/overview` | owner | case_playbook_state, missing_doc_register, deadlines, case_events, case_pending_actions, notifications (count) | — | — | — | — | 404 | — |
| `GET /cases/{id}/timeline` | owner | case_timelines, case_events, facts | — | — | — | — | — | — |
| `POST /cases/{id}/timeline` | owner | cases | case_timelines (kind=manual), case_events | ✔ | — | — | 422 | ✔ |
| `POST /timeline/{id}/verify` | owner | case_timelines | case_timelines (verified_by) | — | — | — | 404 | ✔ |
| `GET /cases/{id}/progress` | owner | case_playbook_state, playbook_steps, missing_doc_register | — | — | — | — | 404 | — |
| `POST /missing-docs/{id}/resolve` | owner | missing_doc_register | missing_doc_register, case_events | — | — | — | 404 | ✔ |
| `DELETE /cases/{id}` | owner | cases | cases (deleted_at), cascade soft-delete (planes 2–5 rows), audit_logs | ✔ | — | enqueue Drive cleanup (authorized folders only, after commit) | 409 `case.has_active_payment` | ✔ |

### 33.4 Category (group §21.4)

| Endpoint | Auth/Role | R | W | TXN | RD | DR | Errors | A |
|---|---|---|---|---|---|---|---|---|
| `GET /categories` | none | case_divisions, case_categories, case_category_divisions, case_subcategories | — | — | cache 5 min | — | — | — |
| `GET /categories/{code}` | none | same | — | — | cache 5 min | — | 404 | — |

### 33.5 Drive (group §21.5)

| Endpoint | Auth/Role | R | W | TXN | RD | DR | Errors | A |
|---|---|---|---|---|---|---|---|---|
| `POST /drive/connect` | user | drive_connections (dup check) | drive_connections (pending) | — | OAuth state | initiate OAuth | 409 `drive.already_connected` | ✔ |
| `GET /drive/callback` | none (state-verified) | drive_connections | drive_connections (active, encrypted tokens), audit_logs | ✔ | state verify | code exchange; enqueue root bootstrap | 400 `drive.state_mismatch` | ✔ |
| `GET /drive/accounts` | user | drive_connections, drive_folders (root status) | — | — | — | — | — | — |
| `POST /drive/{conn}/disconnect` | owner | drive_connections | drive_connections (revoked, tokens destroyed), audit_logs | ✔ | — | remote token revocation (best-effort, after commit) | 404 | ✔ |
| `POST /drive/{conn}/resync` | owner | — | drive_sync_logs (job row) | — | — | enqueue sync sweep | 429 if sweep in flight | ✔ |
| `GET /drive/{conn}/sync-status` | owner | drive_sync_logs | — | — | — | — | — | — |

### 33.6 Document (group §21.6)

| Endpoint | Auth/Role | R | W | TXN | RD | DR | Errors | A |
|---|---|---|---|---|---|---|---|---|
| `GET /cases/{id}/documents` | owner | drive_documents, document_versions | — | — | — | — | 404 | — |
| `POST /cases/{id}/documents/upload-credential` | owner | drive_folders (slot), drive_documents (quota) | — (credential in Redis, TTL 900 s) | — | mint folder-scoped upload token | — | 422 `doc.bad_slot`; 413 `doc.too_large`; 402 `doc.quota` | — |
| `POST /documents/{id}/import-complete` | owner | drive_folders | drive_documents, document_versions, case_events, audit_logs | ✔ | — | verify file exists in slot (metadata call) | 404 `doc.not_found_in_drive`; 409 `doc.checksum_mismatch` | ✔ + enqueue extract |
| `POST /documents/{id}/replace` | owner | drive_documents | document_versions, drive_documents (current pointer), audit_logs | ✔ | — | — | 404 | ✔ + enqueue reprocess |
| `DELETE /documents/{id}` | owner | drive_documents | drive_documents (soft), document_versions, audit_logs | ✔ | — | Drive trash **after commit** (retry + reconcile) | 404 | ✔ |
| `GET /documents/{id}` | owner | drive_documents, document_versions, document_analysis, extraction_runs | — | — | — | — | 404 | — |

### 33.7 AI (group §21.7)

| Endpoint | Auth/Role | R | W | TXN | RD | DR | Errors | A |
|---|---|---|---|---|---|---|---|---|
| `GET /documents/{id}/analysis` | owner | document_analysis, extracted_metadata, extraction_runs | — | — | — | — | 404; 409 `ai.not_processed_yet` | — |
| `POST /documents/{id}/review` | owner | document_analysis | document_analysis (needs_review), audit_logs | — | — | — | 404 | ✔ |
| `GET /cases/{id}/summaries` | owner | ai_summaries | — | — | — | — | 404 | — |
| `GET /summaries/{id}` | owner | ai_summaries, facts (citation join) | — | — | — | — | 404 | — |
| `POST /cases/{id}/summaries/regenerate` | owner | user_consents, ai_summaries | ai_jobs | — | — | — | 409 `consent.required`; 429 if job in flight | ✔ |
| `POST /summaries/{id}/accept` | owner | ai_summaries | ai_summaries (status, supersede), case_events | ✔ | — | — | 409 `summary.already_accepted` | ✔ |
| `GET /jobs/{id}` | owner | ai_jobs | — | — | liveness mirror | — | 404 | — |
| `GET /jobs/stream` | owner | — | — | — | pub/sub tail | — | 404 | — |

### 33.8 Conversation (group §21.8)

| Endpoint | Auth/Role | R | W | TXN | RD | DR | Errors | A |
|---|---|---|---|---|---|---|---|---|
| `GET /cases/{id}/conversations` | owner | conversation_sessions | — | — | — | — | 404 | — |
| `POST /cases/{id}/conversations` | owner | user_consents | conversation_sessions | — | — | — | 409 `consent.required` | ✔ |
| `GET /conversations/{id}` | owner | conversation_messages | — | — | — | — | 404 | — |
| `POST /conversations/{id}/messages` | owner | context assembly (§15.3: cases, facts, document_chunks, ai_summaries, case_pending_actions, case_timelines), user_consents | conversation_messages (final), ai_calls (cost/latency) | ✔ (final row + call ledger) | rate-limit (20/min); SSE channel | — | 409 `consent.required`; 429; 503 `ai.model_unavailable` | ✔ |
| `POST /messages/{id}/feedback` | owner | conversation_messages | conversation_messages (feedback) | — | — | — | 404 | — |

### 33.9 Lawyer (group §21.10)

| Endpoint | Auth/Role | R | W | TXN | RD | DR | Errors | A |
|---|---|---|---|---|---|---|---|---|
| `POST /auth/register?role=lawyer` | none | system_settings | users, lawyers, lawyer_profiles, user_consents, email_verifications, audit_logs | ✔ | rate-limit | — | 422; 409 `auth.email_exists` | ✔ |
| `GET /lawyers/me/dashboard` | lawyer | lawyers, lawyer_subscriptions, lawyer_enquiries, lawyer_profiles | — | — | — | — | 404 | — |
| `GET/PUT /lawyers/me/profile` | lawyer | lawyer_profiles | lawyer_profiles | ✔ | — | photo ref validated against drive_documents | 422 | ✔ |
| `POST /lawyers/me/verification` | lawyer | lawyers, lawyer_verification | lawyer_verification, notifications (admin queue) | ✔ | — | cert file ref validated | 409 `verification.pending` | ✔ |
| `GET /lawyers/me/verification` | lawyer | lawyer_verification | — | — | — | — | — | — |
| `POST/PUT/DELETE /lawyers/me/qualifications` | lawyer | lawyer_qualifications | lawyer_qualifications | ✔ | — | — | 422 | ✔ |
| `PUT /lawyers/me/practice-areas` | lawyer | practice_areas | lawyer_practice_areas | ✔ | — | — | 422 `lawyer.areas_limit` (>10) | ✔ |
| `POST/PUT/DELETE /lawyers/me/locations` | lawyer | states, districts, cities, localities | lawyer_locations | ✔ | — | — | 422 `lawyer.unknown_locality` | ✔ |
| `GET /lawyers/me/enquiries` | lawyer | lawyer_enquiries | — | — | — | — | — | — |
| `POST /enquiries/{id}/respond` | lawyer | lawyer_enquiries | lawyer_enquiries (responded), notifications (citizen) | ✔ | — | — | 409 `enquiry.already_closed` | ✔ |
| `POST /enquiries/{id}/decline` | lawyer | lawyer_enquiries | lawyer_enquiries (declined) | — | — | — | 409 | ✔ |
| `PUT /lawyers/me/visibility` | lawyer | lawyers | lawyers | — | cache bust | — | — | ✔ |

### 33.10 Recommendation / Discovery (group §21.11)

| Endpoint | Auth/Role | R | W | TXN | RD | DR | Errors | A |
|---|---|---|---|---|---|---|---|---|
| `GET /lawyers/search` | none/user | localities, cities, districts, states; lawyers, lawyer_locations, lawyer_practice_areas, lawyer_subscriptions, lawyer_profiles | lawyer_recommendations (impression rows) | — (impression insert batched) | result cache 5 min | — | 422 `search.bad_location` | ✔ (impressions) |
| `GET /lawyers/{id}` | none | lawyer domain (public fields only) | — | — | cache 5 min | — | 404 (invisible/suspended → 404) | — |
| `POST /lawyers/{id}/enquiries` | user | user_consents, lawyers | lawyer_enquiries (consent_ref), user_consents (snapshot row), notifications, lawyer_recommendations (event) | ✔ | — | — | 409 `consent.required`; 429 `enquiry.rate_limited` (3/day/lawyer) | ✔ |
| `GET /locations/suggest` | none | localities, cities, districts | — | — | cache | — | — | — |

### 33.11 Court (group §21.12)

| Endpoint | Auth/Role | R | W | TXN | RD | DR | Errors | A |
|---|---|---|---|---|---|---|---|---|
| `GET /courts` | none | courts, court_levels | — | — | cache 1 h | — | — | — |
| `GET /courts/{id}` | none | courts, court_locations, court_bench_types | — | — | cache 1 h | — | 404 | — |
| `PUT /cases/{id}/court` | owner | courts, court_bench_types, case_court_assignments | case_court_assignments, case_events, audit_logs | ✔ | — | — | 422 `court.bench_not_applicable` | ✔ |

### 33.12 Payment (group §21.13)

| Endpoint | Auth/Role | R | W | TXN | RD | DR | Errors | A |
|---|---|---|---|---|---|---|---|---|
| `POST /payments/intent` | user | pricing_plans, cases (if case_id) | payments (created), audit_logs | ✔ | idempotency key | Razorpay order create (external) | 422 `payment.unknown_product`; 409 `payment.duplicate_intent` | ✔ |
| `POST /payments/webhook` | service (HMAC) | payments | payments (paid), invoices, entitlement target (subscriptions / reports / lawyer_subscriptions), audit_logs | ✔ (single grant TXN) | — | — | 400 `payment.bad_signature`; re-delivery → no-op (idempotent on `gateway_event_id`) | ✔ |
| `GET /payments` | user | payments, invoices | — | — | — | — | — | — |
| `GET /invoices/{id}` | user | invoices | — | — | — | — | 404 | — |
| `GET /pricing` | none | pricing_plans | — | — | cache 5 min | — | — | — |

### 33.13 Subscription (group §21.14)

| Endpoint | Auth/Role | R | W | TXN | RD | DR | Errors | A |
|---|---|---|---|---|---|---|---|---|
| `GET /lawyers/me/premium` | lawyer | lawyer_subscriptions, invoices | — | — | — | — | — | — |
| `PUT /lawyers/me/premium/auto-renew` | lawyer | lawyer_subscriptions | lawyer_subscriptions | — | — | — | 409 `subscription.not_active` | ✔ |
| `POST /lawyers/me/premium/renew` | lawyer | lawyer_subscriptions | payments (→ §33.12) | ✔ | — | — | 409 | ✔ |

### 33.14 Notification (group §21.15)

| Endpoint | Auth/Role | R | W | TXN | RD | DR | Errors | A |
|---|---|---|---|---|---|---|---|---|
| `GET /notifications` | user | notifications | — | — | unread-count cache | — | — | — |
| `POST /notifications/{id}/read` | user | notifications | notifications (read_at) | — | cache update | — | 404 | — |
| `POST /notifications/read-all` | user | notifications | notifications (batch) | ✔ | cache update | — | — | — |

### 33.15 Admin (group §21.16, representative)

All admin mutations: admin session + role + **MFA step-up**; every row below is audit-logged (✔).

| Endpoint | Role | R | W | TXN | RD | DR | Errors | A |
|---|---|---|---|---|---|---|---|---|
| `GET /admin/users` | ops+ | users, user_profiles | — | — | — | — | — | — |
| `POST /admin/users/{id}/suspend` | super | users | users (status), user_sessions (revoke), audit_logs | ✔ | — | — | 409 `user.already_suspended` | ✔ |
| `GET /admin/lawyers` | ops+ | lawyers, lawyer_subscriptions | — | — | — | — | — | — |
| `POST /admin/lawyers/{id}/suspend` | super | lawyers | lawyers (suspended_until), audit_logs | ✔ | cache bust | — | 409 | ✔ |
| `GET /admin/verification-queue` | ops+ | lawyer_verification | — | — | — | — | — | — |
| `POST /admin/verification/{id}/decide` | super | lawyer_verification, lawyers | lawyer_verification, lawyers (bar_verified), notifications, audit_logs | ✔ | — | — | 409 `verification.decided` | ✔ |
| `GET /admin/premium` | finance+ | lawyer_subscriptions | — | — | — | — | — | — |
| `POST /admin/premium/{id}/refund` | finance | lawyer_subscriptions, payments | refunds, payments (totals), lawyer_subscriptions (refunded), audit_logs | ✔ | — | gateway refund **after commit** | 409 `refund.exceeds_paid` | ✔ |
| `GET/POST/PUT /admin/categories*` | super | category domain | category domain, audit_logs | ✔ | cache bust | — | 422 (referential: in-use codes) | ✔ |
| `GET/POST/PUT /admin/courts*` | super | court domain | court domain, audit_logs | ✔ | cache bust | — | 422 | ✔ |
| `POST /admin/courts/import` | super | courts (dedupe) | courts, court_locations, audit_logs | ✔ (bulk, dry-run capable) | — | — | 422 with per-row error list | ✔ |
| `PUT /admin/recommendation/weights` | super | system_settings | system_settings (versioned row), audit_logs | ✔ | cache bust | — | 422 (weight sum ≠ 1.0) | ✔ |
| `GET /admin/analytics/overview` | super+ | analytics_snapshots | — | — | — | — | — | — |
| `GET /admin/audit` | super | audit_logs | — | — | — | — | — | — |
| `GET/PUT /admin/settings/{key}` | super | system_settings | system_settings, audit_logs | ✔ | — | — | 422 typed validation | ✔ |

### 33.16 Internal ops (group §21.17)

| Endpoint | Auth | R | W | Notes |
|---|---|---|---|---|
| `POST /internal/jobs/{id}/requeue` | service token | ai_jobs | ai_jobs (status=requeued) | audit-logged; LAN-only |
| `GET /internal/jobs` | service token | ai_jobs | — | ops triage |
| `POST /internal/sweeps/run` | service token | — | (enqueue) | premium-expiry / consent-sweep / reaper |
| `GET /internal/health/detail` | service token | — | — | DB pool, Redis, Drive token cache, model ping |

### 33.17 The nine mandated consistency checks

| # | Check | Verdict | Evidence |
|---|-------|---------|----------|
| 1 | Every API that reads or writes data has the necessary table | **PASS** | Every R/W cell above names a table that exists in §8; no endpoint references a table outside the schema. |
| 2 | Every database relationship has a corresponding API workflow where required | **PASS (by design)** | Two tables are intentionally **write-only inside other workflows**: `case_number_sequences` (written exclusively inside `POST /cases` TXN, §32.5 — no dedicated endpoint) and `case_status_history` (written by the status-transition service called from case/AI/admin flows — no dedicated endpoint). `refunds` is owned by `POST /admin/premium/{id}/refund` (+ future citizen refund path, same table). All other tables have at least one owning endpoint in §33.1–33.15. |
| 3 | No API refers to a nonexistent table or column | **PASS** | Matrix re-derived from §8 column lists. Edition-1 residue found and corrected: `code` field in §21.3 (list + create) → `case_number`; admin refund row now references `refunds`. |
| 4 | No table contains important business data with no owning workflow | **PASS** | Reverse map: every §8 table appears in at least one R/W cell above, or is a pure reference/seed table (case_divisions, case_categories, court_levels, pricing_plans, playbooks, playbook_steps, legal_refs, deadline_rules, practice_areas, gazetteer) owned by admin CRUD + seed migrations. |
| 5 | Case creation and Drive folder creation handle partial failures | **PASS** | Case row commits first (single TXN incl. sequence allocation); folder bootstrap is an idempotent job keyed `(case_id, slot_code)` with `drive_folders.status='pending'` as the durable marker; retry/backoff; uploads queue until the tree exists (§32.12). No half-created case, no orphan folder. |
| 6 | Payment callbacks are idempotent | **PASS** | `payments.gateway_event_id` UNIQUE; webhook handler: verify HMAC → if `status='paid'` no-op, else single grant TXN (§21.13, §21.18 rule 2). Re-delivery and out-of-order events are safe. |
| 7 | AI jobs can recover from failures | **PASS** | `ai_jobs` state machine (`queued→running→done/failed`, `attempt_count`, `last_error`, retryable/fatal classification); beat re-queues `running` jobs past their lease; tmpfs is empty after crash so re-runs are clean (§14.9, §21.18 rule 3). |
| 8 | Access permissions are enforced at the backend, not only in React | **PASS** | Owner predicate is mandatory in the repository layer for every case-scoped endpoint (lint-enforced); role checks in the router middleware; admin MFA step-up; the negative isolation suite (§27.3) asserts 404 for cross-user access on every owner-scoped endpoint. |
| 9 | Pagination, filtering and search are properly designed | **PASS** | Cursor pagination on all lists (§21.0); case search = `case_number` prefix (indexed) + title FULLTEXT [E] + status/category filters; lawyer search = gazetteer-resolved geo query + scored ranking (§13.4); admin lists cursor-paginated with role-scoped filters. |

### 33.18 Mismatches found & exact corrections (Edition 2)

| # | Mismatch | Correction applied |
|---|----------|--------------------|
| C-1 | §21.3 `GET /cases` response listed `code` | → `case_number` (this edition). |
| C-2 | §21.3 `POST /cases` response listed `code`; creation TXN omitted sequence allocation | → `case_number`; TXN now names `case_number_sequences` allocation (§32.5). |
| C-3 | §21.16 admin refund row did not reference a refund table | → `INSERT refunds` + after-commit gateway call + `payments` totals update (§8.7.6). |
| C-4 | No table existed for sequence allocation / status history / pending actions / refunds / alt identities | → §8.2.12, §8.2.13, §8.4.19, §8.7.6, §8.1.8 added. |

**No other mismatches.** The remaining §21 rows were verified consistent on re-derivation; where §21 prose said "audit" without naming the table, `audit_logs` is the target in every case.

---

## 34. Google Drive Threat Analysis & Failure Recovery

Review Area D: the zero-storage architecture (§9) stress-tested against the real processing lifecycle. The governing invariant: **the user's Drive is the only store for original files; the server touches originals only transiently (tmpfs, RAM) and keeps only derived metadata in MySQL.**

### 34.1 The nine-step temporary-processing lifecycle

Every document passes through exactly these steps. "Owner" = who performs it; "On failure" = what happens and what the user sees.

| # | Step | Owner | Action | On failure |
|---|------|-------|--------|------------|
| 1 | Authorise | Backend | Mint a **folder-scoped, 900 s** upload credential (OAuth token bound to the case's `10_cases.*` slot) | 503 with retry hint; nothing stored; credential never issued without a valid `drive_folders` row |
| 2 | Create folder | Worker (`drive.bootstrap_tree`) | Ensure LegalLib root + case slots exist (idempotent, `drive_folders.status` drives retries) | Row stays `pending`; job retried with backoff; uploads queue behind it (§32.12) |
| 3 | Upload | **Browser → Drive directly** (multipart resumable) | Original file lands in the user's slot; server never proxies bytes | Browser shows progress; partial uploads are garbage-collected by Drive; user retries; no server state to clean |
| 4 | Record metadata | Backend (`import-complete`) | Single TXN: `drive_documents` + `document_versions` + `case_events` + audit; verifies file exists in slot via metadata call | TXN rolls back; user re-submits; orphan Drive file is harmless (user-visible, deletable) |
| 5 | Retrieve | Extract worker | Downloads original to **tmpfs** (RAM disk) under a job-scoped dir | Download retried (3×); file gone in Drive → job `failed`, user told "file moved/deleted — re-upload" |
| 6 | OCR / extract | Extract worker (PaddleOCR/Tesseract) | Text + layout → `extraction_runs` (status) | Per-page errors tolerated; fatal (encrypted/corrupt) → `failed` with reason; **tmpfs dir wiped regardless** |
| 7 | AI analyse | AI worker (model endpoint) | Facts, metadata, summary drafts → `document_analysis`, `facts`, `ai_summaries` (draft) | Retryable → requeue (`attempt_count++`); fatal → `failed`; model outage → job parks in `queued` (lease requeue, §14.9) |
| 8 | Persist | Workers | Derived rows committed; `document_versions.processed_at` set; notifications | Commit is the only durable moment; a crash before commit loses nothing but the work (re-run from step 5) |
| 9 | Discard | Worker (finally-block) | `rm -rf` tmpfs job dir; verified by post-run assertion | If rm fails (shouldn't on tmpfs), boot-time sweep clears stale job dirs older than 24 h; **no original ever leaves RAM** |

**Consequence:** at any instant, the server holds at most *N_workers × avg_file_size* of original bytes in RAM, and zero on disk. Backups, snapshots, and log pipelines can never contain originals.

### 34.2 Data classes — retention, deletion, access, audit

| Class | Where it lives | Retention | Deletion | Who can access | Audit |
|-------|----------------|-----------|----------|----------------|-------|
| **Original files** | User's Drive only | As long as the user keeps them | User deletes in Drive (app detects, §9.8); case deletion → app trashes folder *with authorization*; account deletion → app trashes LegalLib root | Owner user; app-as-user (via encrypted token) | Uploads, imports, trashes logged in `audit_logs` |
| **Temporary extracted text** | tmpfs only (never disk, never DB) | Seconds–minutes (job lifetime) | Automatic (step 9 + boot sweep) | No one — it is never persisted | Extraction runs logged (status, pages, latency); content never logged |
| **AI outputs** (facts, summaries, metadata, chat) | MySQL planes 2–5 | With the case (O-4: default retain-with-case; "purge derived data" option) | Case deletion cascades; account deletion cascades; purge option deletes planes 2–5 rows only | Case owner; admin support access (each read audit-logged, §15.5) | Generation, acceptance, regeneration, cross-plane reads |
| **Persistent memory** (case_playbook_state, case_timelines, case_pending_actions, consent snapshots) | MySQL | With the case | Cascade on case/account deletion | Case owner; admin (audited) | State transitions, timeline edits, verifications |

Note the asymmetry that makes zero-storage defensible: **derived data outlives originals by design** (a user may delete a PDF yet keep the extracted timeline — their choice, O-4), while **originals never outlive the user's authorization** (token revoked ⇒ no access, even to read metadata).

### 34.3 Threat model

| # | Threat | Likelihood | Impact | Mitigation (design point) |
|---|--------|------------|--------|---------------------------|
| T-1 | **Token theft** — attacker obtains a user's Drive token | Low (requires server compromise) | High (full file access) | Tokens encrypted at rest (KEK-wrapped, §9.7); decrypted only in API/worker memory; no token in logs, backups, or admin UI; revocation on disconnect/account deletion; token scope limited to `drive.file` (files the app touched, not the whole drive — [PROPOSED], confirm scope in Phase 0) |
| T-2 | **Scope creep** — app gains more Drive access than needed | Low | Medium | Single static scope set; no dynamic scoping; OAuth state parameter + PKCE; scope asserted at callback (reject if Google returns more than requested) |
| T-3 | **Quota exhaustion** — user's Drive full; uploads fail | Medium | Low (UX) | Quota pre-check at credential mint (`drive_documents` counters vs `storage_quota`); clear error "your Drive is full"; no silent failures |
| T-4 | **Folder deletion by user** — user deletes LegalLib or a case folder | Medium | Low | Sync sweep (§9.8) detects missing roots/folders; surfaces "reconnect or recreate"; DB rows kept (metadata survives); re-creation is idempotent; originals lost are the user's act — app never auto-restores |
| T-5 | **Sync race** — user uploads while sweep runs | Low | Low | Sweep is read-only metadata walk; no locks on Drive; conflicts resolved by DB state (import-complete is the only writer of `drive_documents`); worst case: a file appears one sweep later |
| T-6 | **Backup leakage** — DB dump contains sensitive material | Low | Medium | DB holds *no* original bytes and *no* plaintext tokens (KEK-wrapped ciphertext only); dump-safe by construction; audit_logs redact PII fields on write (§22.6) |
| T-7 | **Model endpoint exfiltration** — AI vendor sees document content | Medium (inherent) | High | Only *derived* inputs sent (extracted text + case context), never raw files; per-vendor data agreement required before launch (O-2); consent `ai_processing` gates every call; `ai_calls` ledger records what was sent (hash + size, not content) |
| T-8 | **Impersonation / cross-tenant access** — user A reads user B's case | Low (bug class) | High | Mandatory `case_id` owner predicate in repository layer (lint-enforced); negative isolation suite (§27.3) per endpoint; 404 (not 403) on cross-user reads |
| T-9 | **Replay of import-complete** — double-submission creates duplicate rows | Low | Low | Idempotency key `(case_id, drive_file_id)` UNIQUE; replay is a no-op returning the existing row |
| T-10 | **Credential mint abuse** — forged upload credentials for another user's folder | Low | High | Credential = short-lived JWT signed by server key, bound to `(user_id, case_id, slot_code)`; verified against `drive_folders` row at mint; 900 s TTL; single-use counter in Redis |

### 34.4 Failure-recovery workflows

**F-1 — Network failure mid-upload (step 3).** Browser resumable upload resumes from last chunk; server state untouched (nothing recorded yet). If the user abandons, Drive's GC removes the incomplete file; no server cleanup needed.

**F-2 — Token refresh storm (many users' tokens expire simultaneously).** Refresh is per-connection, serialized by a Redis lock (`lock:drive_refresh:{conn_id}`); only one refresh in flight; others wait on the cached new token. Google's refresh endpoint is rate-limited per client — the lock prevents us from tripping it. If refresh fails (revoked), connection → `revoked`, user prompted to reconnect; jobs for that connection park in `queued` (no retry storm).

**F-3 — Outage mid-processing (steps 5–8, server crash).** Workers die; tmpfs dies with them (originals gone by construction). On boot: (a) stale tmpfs job dirs swept; (b) `ai_jobs`/`extraction_runs` rows in `running` past lease → requeued (beat); (c) re-run starts at step 5 (re-download from Drive — originals are safe there). No corruption possible because step 8's commit is atomic.

**F-4 — User deleted the folder (T-4) while jobs are queued.** Job reaches step 5, download 404 → job `failed` with `drive.file_missing`; user sees "file not found in Drive — re-upload or restore"; metadata rows stay; re-upload reuses the same `drive_documents` row (version bump).

**F-5 — Quota exceeded (T-3) at import time.** `import-complete` metadata check finds the file absent (upload failed silently in Drive) → 404 `doc.not_found_in_drive` with quota hint; user frees space, re-uploads; no half-rows (step 4 TXN only runs on verified existence).

**F-6 — Drive API degraded/outage (Google side).** All Drive calls go through a single client wrapper with circuit breaker (open after 5×502/503 in 30 s, half-open probe every 60 s). While open: uploads queue in the browser (resumable sessions persist), jobs park, sync sweep skips. Dashboard shows "Drive sync paused" badge. Recovery is automatic; no data loss because the DB never depends on live Drive state for correctness — only for freshness.

### 34.5 Direct-to-Drive vs backend-mediated (O-9 — founder's call)

| Aspect | Direct-to-Drive (default, §9) | Backend-mediated upload |
|--------|-------------------------------|--------------------------|
| Server bandwidth cost | ~zero (bytes bypass us) | Full file bytes through our infra |
| Originals on our disks | Never | Temporarily (needs disk encryption + wipe discipline) |
| Upload reliability | Browser resumable sessions (excellent) | We must build resume/retry ourselves |
| Failure surface | Simpler (§34.4 F-1) | Larger (buffering, disk, network hops) |
| Constraint | Requires user's Drive connection (core product premise) | Would allow "no-Drive" users — contradicts D-3 zero-storage |

**Recommendation: keep direct-to-Drive as the only path for originals** (it *is* the architecture, not a convenience). Two bounded exceptions, both already in the design: (a) **imports** of files the user points at elsewhere use `drive.readonly` metadata + user-initiated copy into their own Drive (still user-stored); (b) **server-generated exports** (privacy export bundle, PDF reports) are *derived data* — generated in tmpfs, delivered as a download link (signed, 24 h TTL), never stored. O-9 stays open for the founder, but the default is settled by D-3.

**Verdict (Area D):** properly designed with one open scope decision (token scope breadth, T-1) to confirm in Phase 0. No structural change required.

---

## 35. Founder Decision Register

Formal register in the mandated nine columns. **Rule of use: nothing below is marked *Confirmed* without evidence of founder approval.** "Not obtained" means the recommendation stands as the working default for planning, and the implementation may proceed on it only once the corresponding gate signs it. Items previously labeled [CONFIRMED] (B-1…B-9) are founder-confirmed business facts from the source documents and are listed at the end **for completeness only — they are not open decisions and need no re-approval.**

### 35.1 Case-number decisions (new in Edition 2)

| Decision ID | Topic | Current position | Options | Recommendation | Impact | Blocking phase | Founder approval | Status |
|---|---|---|---|---|---|---|---|---|
| CD-1 | Meaning & permanence of the `91` prefix | Treated as a fixed, founder-owned constant; generator reads `system_settings.case_number_prefix` (default `91`) | (a) permanent brand constant; (b) configurable per market/locale; (c) derived value (e.g., state index) | (a) — one value at launch; any later change is config + approval, affects new cases only (numbers are immutable, §32.11) | Brand semantics of every case number | Phase 3 (case creation) | Not obtained | Open |
| CD-2 | Division-code width | Request is internally contradictory: pattern shows `D` (1 char), example shows `CIV` (3) | (a) 1 char (`C`/`R`); (b) 3 chars (`CIV`/`CRI`); (c) variable width | (b) — matches the request's own example, leaves room for `FAM`/`LAB`/`CON` divisions later; schema `VARCHAR(3)` accommodates all options | Case-number length (≤62), folder names, all displays | Phase 3 | Not obtained | Open |
| CD-3 | Date timezone in the number | Unspecified | (a) IST (Asia/Calcutta) calendar day; (b) UTC day | (a) — users, courts, and the "daily chronological" intent are IST-bound; UTC would split one local day at 05:30 | `seq_date` semantics; sequence-day boundaries | Phase 3 | Not obtained | Open |
| CD-4 | Sequence scope | Unspecified | (a) one global daily counter; (b) per (day × state × division) | (b) — the number already encodes state+division, so a global counter wastes ~99% of range per state; overflow (§32.7) becomes practically unreachable; matches `case_number_sequences` composite key | PK shape of the sequence table; overflow odds | Phase 3 | Not obtained | Open |
| CD-5 | Name normalisation rules | Unspecified | (a) NFKD → transliterate → slug ≤40 chars `[A-Z0-9-]` (recommended); (b) keep original name as folder; (c) shorter slug (≤20) | (a) — deterministic, display-reversible, keeps total length ≤62 (§32.6) | Folder names; uniqueness; UX | Phase 3 | Not obtained | Open |

### 35.2 Additional decisions surfaced by the Edition-2 review

| Decision ID | Topic | Current position | Options | Recommendation | Impact | Blocking phase | Founder approval | Status |
|---|---|---|---|---|---|---|---|---|
| CD-6 | Payment gateway | **Assumed** Razorpay (India); abstraction layer keeps it swappable | (a) Razorpay only at launch; (b) Razorpay + Stripe/Paddle dual from day one | (a) — one gateway at launch; FR cards handled when FR launches (CD-7) | Webhook contract, refunds, FX handling | Phase 5 (payments) | Not obtained | **Assumed — confirm** |
| CD-7 | Launch geography & languages | B-2 says Chennai + France from day one; O-8 recommends India-only at launch — **the two conflict; founder must arbitrate** | (a) India-only launch, FR schema-ready; (b) full FR parity at launch | (a) — FR = currency/locale/court-model extensions, not a second build | Localisation, court seeds, pricing, RGPD scope | Phase 7 (FR features) | Not obtained | Open (conflicts B-2) |
| CD-8 | Court/jurisdiction taxonomy | 4 court levels, 3 bench types, 25 HCs + SC seeded; admin import tool | (a) curated seed + admin import; (b) full official gazetteer import; (c) minimal (state + free-text court name) | (a) — seed covers launch reality; import tool grows it without code changes | Search accuracy, case-filing UX | Phase 3 (court registry) | Not obtained | Open |
| CD-9 | Premium vs Recommended ranking | Premium = paid placement; Recommended = merit (distance, specialisation, rating) | (a) premium rank boost; (b) strict separation — badge only, no rank boost; (c) boost with visible "Sponsored" label | (b) — protects the trust core (B-8); if (a)/(c) is chosen, disclosure is mandatory | Lawyer revenue model; citizen trust | Phase 5 (discovery) | Not obtained | Open |
| CD-10 | Firm tenant/storage model | B-6: firm segment = isolated self-hosted infrastructure | (a) separate deployment per firm (same codebase, own instance); (b) multi-tenant in one DB; (c) firms use the citizen product + private Drive | (a) — zero cross-tenant risk by construction; (b) rejected (shared-DB tenancy contradicts B-6) | Deployment topology; storage isolation | Post-launch (firm segment) | Not obtained | Open |

### 35.3 Prior open questions (O-1…O-12) re-expressed in register format

| Decision ID | Topic | Current position | Options | Recommendation | Impact | Blocking phase | Founder approval | Status |
|---|---|---|---|---|---|---|---|---|
| O-1 | Citizen AI model endpoint at launch | Licensed endpoint `agentia-max:45674` exists (B-7) | (a) licensed endpoint; (b) commercial per-token API; (c) self-hosted new box | (a) if capacity holds, else (b) | Cost, latency, data-flow (T-7) | Phase 4 start | Not obtained | Open |
| O-2 | Business-model framing | "Citizen without a server" line vs this full server | Clarify commercial framing | Architecture proceeds with full server; AI compute stays swappable | Commercial story only | None (pre-launch narrative) | Not obtained | Open |
| O-3 | Premium lawyer pricing | Illustrative ₹4,999/yr or ₹499/mo | One-time / monthly / annual; amounts | Annual subscription, amount TBD | Revenue; `pricing_plans` seed | Phase 5 | Not obtained | Open |
| O-4 | Retention of extracted text | Default: keep with case | Keep vs purge after report | Keep; purge on case/account deletion; user "purge derived data" option | DPDP posture | None | Not obtained | Open |
| O-5 | Lawyer case access | Contact-only at launch | Contact-only vs shared case view | Contact-only; shared view later (consented) | Feature scope; `drive_permissions` use | Phase 5 | Not obtained | Open |
| O-6 | DPDP/RGPD scope | Conservative fiduciary design (§22) | Legal review outcome | Proceed conservatively; legal sign-off pre-launch | Compliance | Pre-launch (legal) | Not obtained | Open |
| O-7 | Bar-council verification | Manual admin review at launch | Manual vs automated roll lookup | Manual first; automation later | Ops load; admin queue | Phase 5 | Not obtained | Open |
| O-8 | France market parity | India-only launch recommended | Full parity vs India-only + FR later | India-only; FR schema-ready | Scope; see CD-7 | Phase 7 | Not obtained | Open |
| O-9 | Direct in-app upload (bypass Drive) | Drive-only for originals | Drive-only vs hybrid | Drive-only; app may *assist* uploads that still land in the user's Drive (§34.5) | Zero-storage purity | Phase 2 | Not obtained | Open |
| O-10 | Notification channels | In-app + email | + SMS/WhatsApp | In-app + email; SMS later | Cost; provider integration | Phase 6 | Not obtained | Open |
| O-11 | Read-replica threshold | Vertical scale first | Trigger thresholds | Sustained primary CPU >60% or p95 read >200 ms | Infra cost | Phase 7+ | Not obtained | Open |
| O-12 | Admin MFA | TOTP | TOTP vs hardware keys | TOTP | Security posture | Phase 6 | Not obtained | Open |

### 35.4 Confirmed business facts (completeness only — no re-approval needed)

B-1 brand (NYAYALIB/LEGALLIB/junior, domains) · B-2 markets (Chennai + France) · B-3 Drive-first storage · B-4 citizen pricing (free ≤200 KB; ₹999/1,999/2,999/3,999; ₹499 senior review) · B-5 legacy lawyer tiers (copper/silver/gold — **not** the default model; §12–13 implement the Premium + Recommended reframe) · B-6 two-segment rule (citizen shared / firm isolated) · B-7 licensed model endpoint exists · B-8 fact-traceability trust core · B-9 no fine-tuning on client data.

### 35.5 Decision gates (when each must be signed)

| Gate | Decisions that must be signed before it |
|------|----------------------------------------|
| Gate 0 (project start) | CD-1…CD-5 (working defaults exist; sign to freeze the case-number format), O-9, O-2 |
| Phase 3 entry | CD-8 (court taxonomy seed) |
| Phase 4 entry | O-1 (model endpoint) |
| Phase 5 entry | CD-6, CD-9, O-3, O-5, O-7 |
| Phase 6 entry | O-10, O-12 |
| Phase 7 entry | CD-7, O-8, O-11 |
| Pre-launch | O-6 (legal sign-off) |
| Post-launch | CD-10 (firm segment) |

**Planning rule:** every "Open" row above carries a recommendation that is safe to build against (schema and code are written to the recommendation); signing a different option is a bounded change, never a re-architecture — except CD-7 (option b), which would add a full second-market build to the critical path.

---

## 36. Complete System Workflows

End-to-end walkthroughs of the three role journeys, step by step, with the actor responsible at each step: **React** (browser) · **Backend** (FastAPI) · **MySQL** · **Redis** · **Drive** (Google) · **AI workers** (Celery extract/ai) · **External** (email, gateway, model endpoint). These are the flows the E2E suites (§27) replay.

### 36.1 Citizen journey (registration → report purchase)

| # | Step | React | Backend | MySQL | Redis | Drive | AI workers | External |
|---|------|-------|---------|-------|-------|-------|-----------|----------|
| 1 | Register | Form (email, password, language, role, T&C + consent checkboxes) | `POST /auth/register` — hash, validate, single TXN | INSERT users, user_profiles, user_consents, email_verifications, audit | rate-limit (IP+email) | — | — | verification email (SES) |
| 2 | Verify email | Click link → `POST /auth/verify-email` | token check | users.email_verified_at; del verification | — | — | — | — |
| 3 | Log in | Credentials → session cookie | `POST /auth/login` — argon2 check | SELECT users; INSERT user_sessions | rate-limit; session cache | — | — | — |
| 4 | Connect Drive | "Connect Google Drive" → OAuth redirect | `POST /drive/connect` (state mint) → `GET /drive/callback` (exchange) | drive_connections pending → active (encrypted tokens) | OAuth state | authorise (drive.file) | — | Google OAuth |
| 5 | Root bootstrap | "Setting up your library…" badge | — | drive_folders rows pending → ready | — | folders.create LegalLib root (idempotent) | `drive.bootstrap_tree` job | — |
| 6 | Create case | Wizard (title, division, category, court, parties, incident date, summary) | `POST /cases` — consent gate, category/division check | **TXN:** allocate case_number_sequences → INSERT cases, case_events, case_playbook_state, audit | — | — | — | — |
| 7 | Case number assigned | Number shown immediately, immutable thereafter | inside step-6 TXN (§32.5) | case_number written once | — | — | — | — |
| 8 | Case folder bootstrap | — | enqueue `drive.bootstrap_tree(case)` | drive_folders rows for the case slots | — | create `91-TN-CIV-…/` + slots | job | — |
| 9 | Upload document | Drag-drop → mint upload credential → **browser uploads straight to Drive** (resumable) | `POST …/upload-credential` only (no bytes) | — | credential TTL 900 s | file lands in `10_cases.<number>/` | — | — |
| 10 | Import complete | "Saved" → `POST /documents/{id}/import-complete` | verify file exists in slot; single TXN | INSERT drive_documents, document_versions, case_events, audit | — | metadata call | — | — |
| 11 | Extraction | Progress ring on document card | — | extraction_runs queued → running → done | — | download to **tmpfs** | extract worker (PaddleOCR/Tesseract) | — |
| 12 | AI analysis | — | — | document_analysis, facts, extracted_metadata, ai_summaries (draft) | — | — | ai worker (model endpoint) | model endpoint (O-1) |
| 13 | Memory persisted | Timeline/progress update | workers commit derived rows | planes 2–5 (facts, timelines, playbook state, pending actions) | — | — | — | — |
| 14 | Dashboard | Case grid, progress ring, next-action card, alerts | `GET /cases`, `GET /cases/{id}/overview` | SELECTs (owner predicate) | unread counts | — | — | — |
| 15 | Ask the case (chat) | Chat pane (SSE streaming) | `POST /conversations/{id}/messages` — context assembly (§15.3), consent gate | conversation_messages, ai_calls | rate-limit 20/min; SSE channel | — | ai worker | model endpoint |
| 16 | Discover lawyers | Search (location + area) → ranked list (Recommended = merit; Premium badge separate, CD-9) | `GET /lawyers/search` | gazetteer + lawyer tables; impression rows | result cache 5 min | — | — | — |
| 17 | Send enquiry | Enquiry form (case excerpt + contact) | `POST /lawyers/{id}/enquiries` — consent snapshot, rate-limit | lawyer_enquiries, user_consents (snapshot), notifications | rate-limit 3/day/lawyer | — | — | — |
| 18 | Lawyer responds | Notification → contact exchange | `POST /enquiries/{id}/respond` | lawyer_enquiries (responded), notification | — | — | — | — |
| 19 | Buy report tier | Checkout (₹999–₹3,999 by volume) | `POST /payments/intent` → gateway order → webhook grant | payments, invoices, report entitlement (TXN, idempotent) | idempotency key | — | — | Razorpay (CD-6) |
| 20 | Receive report | Report viewer (facts cited to pages, B-8) | report assembly from planes 2–5 | ai_summaries (accepted), facts | — | — | — | — |
| 21 | Optional senior review | ₹499 add-on | same payment path | entitlement | — | — | — | — |

### 36.2 Lawyer journey (signup → activated premium)

| # | Step | React | Backend | MySQL | Redis | Drive | AI workers | External |
|---|------|-------|---------|-------|-------|-------|-----------|----------|
| 1 | Register (role=lawyer) | Signup + bar state/number | `POST /auth/register?role=lawyer` | users, lawyers, lawyer_profiles, consents, verifications, audit | rate-limit | — | — | email |
| 2 | Profile | Bio, photo (Drive ref), languages, courts served | `PUT /lawyers/me/profile` | lawyer_profiles | — | photo ref validated | — | — |
| 3 | Qualifications | Degree list + certificate refs | CRUD `/lawyers/me/qualifications` | lawyer_qualifications | — | cert refs validated | — | — |
| 4 | Practice areas | ≤10 areas, one primary | `PUT /lawyers/me/practice-areas` | lawyer_practice_areas | — | — | — | — |
| 5 | Locations | Home city + practice localities | CRUD `/lawyers/me/locations` | lawyer_locations (gazetteer-validated) | — | — | — | — |
| 6 | Submit verification | Bar certificate upload (to own Drive) + notes | `POST /lawyers/me/verification` | lawyer_verification (submitted); admin-queue notification | — | file ref | — | — |
| 7 | Admin decision | Status poll | `POST /admin/verification/{id}/decide` (MFA) | lawyer_verification, lawyers.bar_verified, notification | — | — | — | — |
| 8 | Choose premium plan | Plan picker (O-3 amounts) | `POST /payments/intent` (product=premium) | payments (created) | idempotency | — | — | Razorpay |
| 9 | Subscription active | Premium badge on profile | webhook grant TXN | payments (paid), invoices, lawyer_subscriptions (active) | — | — | — | — |
| 10 | Receive enquiries | Enquiry inbox (case excerpt + contact) | `GET /lawyers/me/enquiries` | lawyer_enquiries | — | — | — | — |
| 11 | Respond / decline | Reply with contact details | `POST /enquiries/{id}/respond` | lawyer_enquiries (responded); citizen notification | — | — | — | — |
| 12 | Dashboard | Badges, unread enquiries, profile score, renewal date | `GET /lawyers/me/dashboard` | aggregated SELECTs | — | — | — | — |

### 36.3 Admin journey (login → audit)

| # | Step | React | Backend | MySQL | Redis | Drive | AI workers | External |
|---|------|-------|---------|-------|-------|-------|-----------|----------|
| 1 | Login + MFA | Admin login → TOTP step-up (O-12) | auth + MFA gate | users, user_sessions | MFA step-up state | — | — | — |
| 2 | Dashboard | KPI cards (users, cases, jobs, revenue) | `GET /admin/analytics/overview` | analytics_snapshots | — | — | — | — |
| 3 | Users | Search, view, suspend | `GET /admin/users`, `POST …/suspend` | users, user_sessions (revoke), audit | — | — | — | — |
| 4 | Lawyer roster | Filter by status/premium | `GET /admin/lawyers` | lawyers, lawyer_subscriptions | — | — | — | — |
| 5 | Verification queue | Review bar certificates | `GET /admin/verification-queue`, `POST …/decide` | lawyer_verification, lawyers, notifications, audit | — | cert file (view-only) | — | — |
| 6 | Categories | Tree editor (divisions ↔ categories ↔ subcategories) | admin category CRUD | category domain, audit | cache bust | — | — | — |
| 7 | Courts | Registry editor + bulk import (dry-run) | admin court CRUD + import | courts, court_locations, audit | cache bust | — | — | — |
| 8 | Premium & refunds | Roster, renewals, refunds | `GET /admin/premium`, `POST …/refund` | refunds, payments, lawyer_subscriptions, audit | — | — | — | gateway refund (post-commit) |
| 9 | Recommendation config | Weight sliders (distance/specialisation/rating/recency) | `PUT /admin/recommendation/weights` | system_settings (versioned), audit | cache bust | — | — | — |
| 10 | Settings | Key-value editor (typed) | `GET/PUT /admin/settings/{key}` | system_settings, audit | — | — | — | — |
| 11 | Audit explorer | Filter by actor/action/target/date | `GET /admin/audit` | audit_logs | — | — | — | — |

### 36.4 DIAGRAM 13 — User registration & Drive connection

```mermaid
sequenceDiagram
    autonumber
    participant U as Citizen (React)
    participant A as API (FastAPI)
    participant M as MySQL
    participant R as Redis
    participant D as Google Drive
    participant J as Workers

    U->>A: POST /auth/register (email, password, consents)
    A->>M: TXN: users + user_profiles + user_consents + email_verifications
    A->>R: rate-limit counters
    A-->>U: 201 user_id, verification_sent
    Note over U,A: verification email via SES
    U->>A: POST /auth/verify-email (token)
    A->>M: users.email_verified_at
    U->>A: POST /drive/connect
    A->>M: drive_connections (pending)
    A->>R: OAuth state
    A-->>U: redirect to Google OAuth
    U->>D: authorise (drive.file scope)
    D-->>U: code + state
    U->>A: GET /drive/callback
    A->>M: TXN: drive_connections (active, encrypted tokens)
    A->>J: enqueue drive.bootstrap_tree
    J->>D: folders.create LegalLib root (idempotent)
    J->>M: drive_folders pending to ready
    A-->>U: connected
```

### 36.5 DIAGRAM 14 — Payment workflow (report tier or premium)

```mermaid
sequenceDiagram
    autonumber
    participant U as User (React)
    participant A as API (FastAPI)
    participant M as MySQL
    participant G as Gateway (Razorpay)
    participant W as Webhook handler

    U->>A: POST /payments/intent (product, case_id?)
    A->>M: TXN: payments (created) + audit
    A->>G: create order (external call)
    G-->>A: order_id
    A-->>U: order_id + gateway_url
    U->>G: checkout, pay (card / UPI)
    G-->>W: webhook (HMAC-signed, gateway_event_id)
    W->>W: verify signature
    alt first delivery
        W->>M: TXN: payments (paid) + invoices + entitlement grant
    else re-delivery
        W->>M: no-op (gateway_event_id UNIQUE)
    end
    W-->>G: 200 ok
    U->>A: GET /payments
    A-->>U: status paid
    Note over U: entitlement unlocked (report tier or premium badge)
```

**Cross-journey invariants (all three):** every state change is a single MySQL TXN; every external effect (email, Drive, gateway) happens **after commit** with retry; every privileged mutation is audit-logged; no journey depends on a live external call for correctness — only for freshness.

---

## 37. Detailed Phase Execution Plans

Operational companion to §26 (which defines the phase *gates*): each phase below carries the fifteen mandated fields — Objective · Modules · Backend tasks · Frontend tasks · DB tables & migrations · APIs · Integrations · Dependencies · Security · Unit tests · Integration tests · E2E tests · Acceptance criteria · Definition of Done · Risks & rollback. Durations are planning estimates for the team shape in §26.

### 37.1 Phase 0 — Foundations (≈2 weeks)

- **Objective:** a deployable, observable skeleton with CI/CD, secrets, environments, and confirmed external dependencies — so every later phase ships to staging from day one.
- **Modules:** infrastructure, configuration, logging/metrics; D-6 synthetic-data generator (seed scripts for users, cases, documents, lawyers).
- **Backend tasks:** FastAPI app skeleton (router layout per §21 groups); Docker Compose (api, workers, mysql, redis, prometheus, grafana); Alembic baseline; `/health` + `/internal/health/detail`; config system (`system_settings` + env); Sentry + Prometheus wiring; Celery queues (extract/ai/sync/default) + beat.
- **Frontend tasks:** React 19 + Vite + TS scaffold; router + layout + theme; i18n scaffold (en-IN, fr stub); OpenAPI-driven API client committed to `apps/web`; error/loading conventions.
- **DB tables & migrations:** baseline migration (empty schema); `system_settings` seed (incl. `case_number_prefix='91'`, `drive_folder_template`).
- **APIs:** `GET /health`, `GET /api/v1/version` only.
- **Integrations:** model endpoint smoke test (O-1 — capacity check on `agentia-max:45674`); SES account + sending domain; GitHub Actions (lint, typecheck, test, build, deploy-staging).
- **Dependencies:** none.
- **Security:** TLS everywhere; secrets in manager (never in compose files); base rate limiting; dependency audit in CI.
- **Unit tests:** config loading, health logic, synthetic-data generator determinism.
- **Integration tests:** MySQL/Redis connectivity (Testcontainers); worker round-trip.
- **E2E tests:** smoke — landing page loads, health endpoint green in staging.
- **Acceptance criteria:** staging deploy from PR merge <10 min; health green; metrics visible in Grafana; model endpoint answered a 3-message synthetic conversation.
- **Definition of Done:** CI green; staging live; runbook v0 (deploy, rollback, secrets rotation); O-1 answered.
- **Risks & rollback:** model endpoint capacity shortfall → switch to option (b) commercial API (config-only change); staging infra flakiness → pin Compose versions.

### 37.2 Phase 1 — Identity & Consent (≈3 weeks)

- **Objective:** citizens and lawyers can register, verify, log in, manage sessions/profiles, and exercise the consent ledger — the trust substrate everything else builds on.
- **Modules:** C1 (auth), C2 (profile/sessions), C19 (consent center, first cut).
- **Backend tasks:** register/login/logout/verify/reset/change-password (argon2id); session management (cookie, kill, logout-all); profile CRUD with gazetteer validation; consent ledger (grant/withdraw, versioned rows, snapshot helper); email templates; audit-log writer wired globally.
- **Frontend tasks:** auth screens (register w/ consent checkboxes, login, verify, reset); account settings (profile, sessions list, logout-all); consent center (per-purpose status + withdraw with consequence warnings).
- **DB tables & migrations:** §8.1 — users, user_profiles, user_sessions, user_consents, email_verifications, auth_identities, audit_logs; gazetteer seed (states, districts, cities, localities).
- **APIs:** §21.1 (Auth), §21.2 (User).
- **Integrations:** SES (transactional email).
- **Dependencies:** Phase 0.
- **Security:** argon2id params pinned; rate limits (auth, reset); session cookies (HttpOnly, Secure, SameSite=Lax); no password oracle on reset; consent withdrawal enqueues sweep job.
- **Unit tests:** password hashing/verification; token lifecycle (expiry, reuse rejection); consent state machine; gazetteer validation.
- **Integration tests:** full auth flows against Testcontainers MySQL; session isolation; consent snapshot immutability.
- **E2E tests:** register → verify → login → profile edit → consent withdraw → session list.
- **Acceptance criteria:** a new user completes the whole identity journey in staging; withdrawn consent is reflected in the ledger and in the sweep job.
- **Definition of Done:** §21.1/§21.2 endpoints pass negative tests (wrong token, expired, cross-user session); audit rows present for every mutation.
- **Risks & rollback:** email deliverability (SPF/DKIM misconfig) → SES sandbox fallback + retry queue; consent model ambiguity → ledger is append-only, so clarifications add rows, never rewrite history.

### 37.3 Phase 2 — Drive Connection (≈3 weeks)

- **Objective:** users connect their Google Drive; the app bootstraps the LegalLib tree, stores encrypted tokens, and runs the sync sweep — zero-storage is now real.
- **Modules:** C3 (Drive).
- **Backend tasks:** OAuth flow (state + PKCE, scope assertion); token encryption (KEK-wrapped DEKs, §9.7); `drive.bootstrap_tree` worker (idempotent root + lazy case slots); sync sweep (metadata walk, deletion detection); disconnect/resync; circuit-breaker wrapper around all Drive calls (§34.4 F-6).
- **Frontend tasks:** "Connect Drive" screen (permission explainer); Drive accounts screen (status, last sync, resync); sync-paused badge.
- **DB tables & migrations:** drive_connections, drive_folders, drive_permissions, drive_sync_logs.
- **APIs:** §21.5 (Drive).
- **Integrations:** Google OAuth + Drive API (token scope breadth = T-1, confirm in Phase 0).
- **Dependencies:** Phase 1 (accounts exist).
- **Security:** tokens encrypted at rest, decrypted only in-process; OAuth state single-use; scope asserted at callback; revocation on disconnect (remote best-effort + local destroy).
- **Unit tests:** token crypto round-trip + KEK rotation; bootstrap idempotency logic; sweep diff detection; circuit-breaker state machine.
- **Integration tests:** OAuth against a mock Google (state mismatch, scope creep, refresh storm F-2); bootstrap against mock Drive (double-run, partial failure F-3).
- **E2E tests:** connect → root folder exists in Drive → disconnect → tokens destroyed → reconnect.
- **Acceptance criteria:** connect/disconnect cycle clean in staging; a deleted root folder is detected within one sweep and surfaced.
- **Definition of Done:** no plaintext token in DB dump (verified by test); bootstrap survives injected Drive outage (row stays `pending`, recovers).
- **Risks & rollback:** Google API quota limits → per-connection serialization + backoff already in design; scope decision (T-1) delayed → ship with `drive.file`, widen later is a re-connect.

### 37.4 Phase 3 — Citizen Case Management (≈4 weeks)

- **Objective:** the citizen core: create a case with its standardized number, get the Drive folder, upload documents, see timeline/progress, and manage consents/deletion.
- **Modules:** C4 (cases), C5 (categories), C6 (courts), C7 (documents), C8 (timeline), C12 (progress/playbook), C13 (missing docs), C19 (privacy: export + deletion); A6, A7 (category + court admin).
- **Backend tasks:** case-creation TXN with case-number allocation (§32.5, T1–T15); category tree service; court registry service + bulk import (dry-run); upload-credential minting; import-complete (idempotent); timeline (curated/manual/verify); playbook state + missing-doc register; consent export + account deletion workflow (§22.7); admin category/court editors.
- **Frontend tasks:** case wizard; citizen dashboard (grid, progress ring, next action); case tabs (documents/timeline/progress); category + court pickers; privacy center (export, delete, purge option); admin category/court editors.
- **DB tables & migrations:** §8.2 cases domain (12 tables incl. `case_number_sequences`, `case_status_history`), §8.4.19 `case_pending_actions`, §8.6 courts (5 tables), gazetteer top-ups.
- **APIs:** §21.3 (Case), §21.4 (Category), §21.12 (Court), §21.2 privacy endpoints, §21.16 admin category/court.
- **Integrations:** Drive (folder bootstrap, upload credentials, metadata verify).
- **Dependencies:** Phase 2 (Drive connected); CD-1…CD-5 signed (Gate 0); CD-8 signed (Phase 3 entry).
- **Security:** mandatory owner predicate (lint-enforced); ownership-isolation negative suite per endpoint; case-number immutability enforced in code.
- **Unit tests:** case-number generator T1–T15 (concurrency, overflow, normalisation, immutability); category/division validation; playbook progression.
- **Integration tests:** case-creation TXN atomicity (inject failure mid-TXN → no partial rows); sequence allocation under 50 parallel creates; deletion cascade incl. Drive cleanup job.
- **E2E tests:** full case-creation journey (wizard → number → folder → upload → import); deletion workflow end-to-end incl. Drive revocation; admin category/court CRUD.
- **Acceptance criteria:** a citizen creates a case in staging, sees its number + folder, uploads 3 documents, and the timeline/playbook reflect them; user A can never read user B's case (suite proves it).
- **Definition of Done:** T1–T15 green in CI; isolation suite green; synthetic seed data refreshed for this phase's screens.
- **Risks & rollback:** gazetteer data quality (A8 module exists to fix it); playbook depth creep → cap at the mandated playbooks incl. First-10-Minutes; case-number format dispute → CD-1…CD-5 gate prevents mid-phase change.

### 37.5 Phase 4 — AI Processing (≈5 weeks)

- **Objective:** documents become traceable knowledge: extraction, AI analysis, summaries, and case chat — with the fact-traceability guarantee (B-8) and the tmpfs-only original handling (§34.1).
- **Modules:** C9 (AI analysis), C10 (summaries), C11 (chat); §14 pipeline.
- **Backend tasks:** extract worker (download → tmpfs → PaddleOCR/Tesseract → chunks → wipe); ai worker (facts, metadata, summary drafts); `ai_jobs` state machine (lease, retry, requeue, beat); context assembly (§15.3); chat SSE (streaming + final-row persistence); summary accept/regenerate; consent gating on every model call; `ai_calls` ledger.
- **Frontend tasks:** document analysis view (facts w/ page citations, confidence, review flag); summary cards (draft → accepted, supersede chain); chat pane (SSE, citations inline, feedback buttons); job progress indicators.
- **DB tables & migrations:** §8.4 extraction/analysis (extraction_runs, document_chunks, document_analysis, facts, fact_sources, fact_conflicts, fact_corrections, extracted_metadata); §8.5 AI (ai_summaries, ai_jobs, ai_calls); §8.3 conversations (conversation_sessions, conversation_messages).
- **APIs:** §21.7 (AI), §21.8 (Conversation).
- **Integrations:** model endpoint (O-1 confirmed); PaddleOCR/Tesseract (CPU containers).
- **Dependencies:** Phase 3 (documents exist); O-1 signed (Phase 4 entry).
- **Security:** consent `ai_processing` gates all model calls; only derived text leaves the server (never originals, T-7); tmpfs hygiene (step 9 + boot sweep); rate limits (chat 20/min).
- **Unit tests:** chunking + overlap; citation integrity (every fact → source page); job state machine transitions; context-assembly query shapes.
- **Integration tests:** pipeline on synthetic documents (text + scanned image); crash-recovery (kill worker mid-job → requeue → clean re-run, §34.4 F-3); consent withdrawal mid-pipeline stops queued jobs.
- **E2E tests:** upload → extraction → analysis → summary → accept → chat question citing the document.
- **Acceptance criteria:** a 10-page scanned PDF produces a summary whose every claim links to a page; killing the ai worker mid-run loses no data and recovers within one beat interval.
- **Definition of Done:** pipeline E2E green; crash-recovery test green; `ai_calls` ledger complete for every model call in staging.
- **Risks & rollback:** model latency/capacity → queue depth caps + 503 `ai.model_unavailable` (already designed); OCR quality on poor scans → per-page error tolerance + "needs review" flag; model vendor data terms (T-7) unsigned → hold Phase 4 start.

### 37.6 Phase 5 — Lawyer Marketplace (≈4 weeks)

- **Objective:** lawyers onboard (profile, qualifications, areas, locations, bar verification), citizens discover them honestly (Recommended = merit, Premium = badge, CD-9), and enquiries flow with consent snapshots.
- **Modules:** L1–L12 (lawyer domain), C14 (discovery), C15 (enquiries).
- **Backend tasks:** lawyer onboarding services; verification queue + admin decision; qualification/location CRUD (gazetteer-validated); discovery scoring (distance, specialisation, rating, recency — weights in `system_settings`, versioned); impression + event logging; enquiry flow (consent snapshot, rate limits, respond/decline); premium subscription state (plan selection; payment itself lands in Phase 6).
- **Frontend tasks:** lawyer dashboard; profile/qualification/area/location editors; verification status screen; citizen search (map-lite list, filters, Recommended/Premium distinction); enquiry composer + inbox (both sides).
- **DB tables & migrations:** §8.3 lawyer domain (lawyers, lawyer_profiles, lawyer_qualifications, lawyer_practice_areas, lawyer_locations, lawyer_verification, lawyer_enquiries, lawyer_subscriptions, lawyer_recommendations); `pricing_plans` seed (premium placeholder, O-3).
- **APIs:** §21.10 (Lawyer), §21.11 (Recommendation/Discovery), §21.14 (Subscription, state-only).
- **Integrations:** none new (payment gateway arrives in Phase 6).
- **Dependencies:** Phase 1 (identity), Phase 3 (cases exist for enquiry excerpts); CD-6, CD-9, O-3, O-5, O-7 signed (Phase 5 entry).
- **Security:** consent snapshot on every enquiry; rate limits (3/day/lawyer); invisible/suspended lawyers return 404 (not 403); admin verification actions MFA-gated + audited.
- **Unit tests:** scoring determinism + weight-sum validation; consent gating; location validation; visibility rules.
- **Integration tests:** enquiry lifecycle (create → respond → decline paths); verification queue (submit → decide → notification); search with synthetic lawyer population (ranking stability).
- **E2E tests:** lawyer onboarding → verification approved → appears in search → citizen enquiry → lawyer response → contact exchange.
- **Acceptance criteria:** a verified lawyer with 2 practice locations is discoverable by locality + area; an enquiry carries the correct consent snapshot and rate-limits correctly.
- **Definition of Done:** discovery E2E green; zero cross-lawyer data leakage in negative suite; weights changeable from admin without deploy.
- **Risks & rollback:** bar-verification ops load (O-7 manual) → queue SLA + bulk-decision tool; pricing undecided (O-3) → subscription state works with placeholder plan, amounts are config; ranking trust complaints → CD-9 gate forces the decision before launch, not after.

### 37.7 Phase 6 — Payments & Notifications (≈3 weeks)

- **Objective:** money and messages: report-tier purchases, premium subscriptions, refunds, and the notification center (in-app + email).
- **Modules:** C16 (payments, citizen side), C17 (notifications), L7 (premium, payment side).
- **Backend tasks:** payment intent + gateway order; webhook handler (HMAC verify, idempotent grant TXN, entitlement routing: report / premium / senior review); invoices; refunds (admin, `refunds` table, post-commit gateway call); notification service (create, read, read-all, unread counts); email dispatch for critical notifications; premium-expiry sweep (beat).
- **Frontend tasks:** checkout flow (tier picker, gateway redirect/SDK, result states); payment history + invoices; notification bell + list + deep links; premium status/renewal screens (lawyer).
- **DB tables & migrations:** §8.7 payments (payments, invoices, refunds), notifications.
- **APIs:** §21.13 (Payment), §21.15 (Notification), §21.14 (Subscription, full).
- **Integrations:** Razorpay (CD-6 confirmed) — orders, webhooks, refunds; SES (notification emails).
- **Dependencies:** Phase 4 (reports exist to sell), Phase 5 (premium product exists).
- **Security:** webhook HMAC + `gateway_event_id` idempotency; refunds MFA + finance role + audit; no payment data in logs.
- **Unit tests:** idempotency (replay, out-of-order); entitlement routing; refund math (≤ paid); expiry sweep transitions.
- **Integration tests:** webhook replay storm (10× same event → one grant); refund → subscription revoked → lawyer badge removed; notification fan-out.
- **E2E tests:** buy report tier → entitlement → report unlocks; subscribe premium → badge; refund → reversal; notification deep-link opens the right screen.
- **Acceptance criteria:** a full purchase cycle in staging with the gateway sandbox; a replayed webhook changes nothing; a refund reverses the entitlement within one sweep.
- **Definition of Done:** payment E2E green; idempotency test green; every entitlement change audit-logged.
- **Risks & rollback:** gateway sandbox limits → recorded fixtures for CI; webhook misconfiguration → signature failure = reject + alert (no silent drops); FX/FR payments deferred with CD-7.

### 37.8 Phase 7 — Reports, Admin & Analytics (≈4 weeks)

- **Objective:** the product's promise made tangible (traceable reports) plus the full admin console and analytics that run the business.
- **Modules:** C16 report assembly, A1–A13 (admin), analytics.
- **Backend tasks:** report assembler (tiers by document volume, B-4; facts cited to pages; "reviewed by" block for senior review, §14.10); PDF generation (tmpfs, signed download link 24 h); admin CRUD (users, lawyers, verification, categories, courts, premium, settings, recommendation weights); analytics snapshot jobs (nightly); audit explorer; export bundles (privacy).
- **Frontend tasks:** report viewer (citations, page jumps, print); admin console (all A-modules); analytics dashboards; audit explorer UI.
- **DB tables & migrations:** analytics_snapshots; report artifact metadata (links, not bytes — files are tmpfs + signed links).
- **APIs:** §21.16 (Admin), report endpoints, analytics endpoints.
- **Integrations:** PDF engine; gateway (refund paths exercised here in prod-shape).
- **Dependencies:** Phase 4 (knowledge planes), Phase 6 (payments); CD-7, O-8, O-11 signed (Phase 7 entry).
- **Security:** admin MFA step-up on every mutation; role matrix enforced in middleware; audit explorer itself audited; PII redaction in analytics.
- **Unit tests:** report tier selection by volume; citation rendering; snapshot aggregation; role matrix.
- **Integration tests:** admin CRUD + audit trail completeness; analytics snapshot vs raw tables (reconciliation test); export bundle completeness.
- **E2E tests:** admin journey (§36.3) end-to-end; report purchase → PDF with working page citations; senior-review annotation flow.
- **Acceptance criteria:** an admin performs every §36.3 step in staging; a ₹3,999 report renders with 100% of claims cited; analytics reconcile with raw tables to the row.
- **Definition of Done:** admin E2E green; report citation test green; audit explorer finds any seeded mutation by actor/action/date.
- **Risks & rollback:** report complexity creep → tier templates are fixed, content comes only from planes 2–5; analytics drift → nightly reconciliation alert; FR parity (if CD-7 = option b) is a separate workstream, not hidden here.

### 37.9 Phase 8 — Hardening & Launch (≈3 weeks)

- **Objective:** prove the system under load and in failure, close the compliance loop, and cut over to production behind the launch gate.
- **Modules:** all (regression), operations, compliance.
- **Backend tasks:** k6 load profiles (auth, search, chat, upload-credential); chaos drills (kill api/worker/mysql-primary per §34.4 scenarios); backup/restore drill (DB + KEK + config); alert tuning (Prometheus rules, Sentry triage); performance pass (index review, N+1 hunt, pool sizing); OpenAPI freeze + client regeneration.
- **Frontend tasks:** accessibility pass (WCAG AA on core journeys); mobile QA (case wizard, chat, search on small screens); Lighthouse budget (performance ≥80 on core pages); offline/degraded-state polish.
- **DB tables & migrations:** none new — index review, partitioning check (audit_logs, ai_calls monthly), FK audit.
- **APIs:** `/api/v1` frozen (additive-only rule, §21.18 rule 6).
- **Integrations:** production cutover (DNS, SES production, Razorpay live keys, Google production OAuth client).
- **Dependencies:** Phases 0–7 complete; O-6 legal sign-off; O-10/O-12 signed.
- **Security:** pre-launch security review (threat model §34.3 walked line by line); secret rotation; rate-limit finals; DPDP consent-record export test (O-6).
- **Unit tests:** coverage gate (≥80% on services, 100% on case-number + payment idempotency modules).
- **Integration tests:** full regression suite (all phases) green twice in a row.
- **E2E tests:** Playwright full-journey regression (citizen §36.1, lawyer §36.2, admin §36.3) + k6 soak (4 h at 2× expected peak) + restore drill from backup.
- **Acceptance criteria:** p95 API latency <300 ms at 2× peak; zero data-loss in any chaos scenario; backup restored to a clean instance in <1 h; all launch-gate items in §26 ticked.
- **Definition of Done:** launch checklist signed; runbook v1 (incident, rollback, data deletion request, gateway incident); on-call rota set.
- **Risks & rollback:** performance surprise → vertical scale first (O-11), replica only if triggered; load test exposes Drive quota issues → per-user upload pacing (credential TTL already bounds it); launch slip → cut scope to citizen core (Phases 1–4 + 6 report path), defer lawyer marketplace to launch+2 weeks (it is a separable surface).

---

## 38. Quality-Control Checklist & Final Report

### 38.1 QC checklist (18 mandated items)

| # | QC item | Verifies | Result |
|---|---------|----------|--------|
| 1 | Case-number convention consistent across every section (identifier strategy §7.2, folder tree §9.4, court diagram §11, dashboard §19, API examples §21.3, spec §32) | no `NY-YYYY-NNNNN` residue anywhere; `91-SS-D-YYMMDD-CCCC-NAME` used uniformly; lawyer `LAW-#####` and payment `PAY-2026-#####` codes untouched | ✅ PASS (grep-verified: 0 occurrences of the old pattern) |
| 2 | Schema completeness: every launch table justified by a named screen, API, or invariant | §8.10 matrix (~62 tables) cross-checked against §16–18 module catalogs and §33 matrix | ✅ PASS |
| 3 | No API references a nonexistent table or column | §33.17 check 3 (matrix re-derived from §8 column lists) | ✅ PASS (2 residual `code` fields found & corrected, C-1/C-2) |
| 4 | Every database relationship has an owning workflow where required | §33.17 check 2 (incl. intentional write-only tables `case_number_sequences`, `case_status_history`) | ✅ PASS |
| 5 | Case creation + Drive folder creation handle partial failure | §32.12, §33.17 check 5, §34.4 F-1/F-3 | ✅ PASS |
| 6 | Payment callbacks are idempotent | §33.17 check 6 (`gateway_event_id` UNIQUE + single grant TXN) | ✅ PASS |
| 7 | AI jobs recover from failure | §33.17 check 7 (lease requeue, tmpfs-clean re-run, §34.4 F-3) | ✅ PASS |
| 8 | Access permissions enforced at the backend, not only React | §33.17 check 8 (mandatory owner predicate, lint + negative suite) | ✅ PASS |
| 9 | Pagination, filtering, search properly designed | §33.17 check 9 (cursor pagination, indexed case-number prefix, gazetteer geo search) | ✅ PASS |
| 10 | Drive threat model + failure recovery complete | §34.3 (T-1…T-10) + §34.4 (F-1…F-6) | ✅ PASS (one scope decision open: T-1 token scope) |
| 11 | All mandated diagrams present and syntactically valid | 14 Mermaid diagrams (13 mandated + DIAGRAM 12 persistent-memory added in review) | ✅ PASS |
| 12 | Phase execution plans: Phases 0–8 × 15 fields each | §37.1–37.9 (Objective…Risks/rollback, all fifteen present per phase) | ✅ PASS |
| 13 | End-to-end workflows for all three roles | §36.1 citizen (21 steps), §36.2 lawyer (12), §36.3 admin (11) — every step names its actors | ✅ PASS |
| 14 | Decision register: exact nine columns; nothing "Confirmed" without founder evidence | §35 (CD-1…CD-10, O-1…O-12; B-1…B-9 listed for completeness only) | ✅ PASS |
| 15 | Cross-references resolve | §9.5, §12.4, §13.4, §14.7, §10, §15.3, §20.5, §22.6–22.13, §23.5–23.9, §24.6, §25.4, §27.5, §27.7 + all §31–§38 internal refs | ✅ PASS |
| 16 | Business facts consistent with source documents | B-1…B-9 (brand, markets, Drive-first, pricing, two-segment, model endpoint, traceability, no fine-tuning) | ✅ PASS |
| 17 | Stack & configuration consistent (Python 3.12/FastAPI/SQLAlchemy 2.0/Alembic/Celery 5/Redis 7/MySQL 8.4/React 19/Vite/TS/Razorpay/PaddleOCR/Cloudflare/Docker Compose/GitHub Actions/Prometheus-Grafana-Sentry/pytest-Testcontainers-Playwright-k6) | §6, §26, §37 agree; modular monolith (D-1), zero-storage (D-3), consent ledger (D-5), synthetic dev data (D-6) | ✅ PASS |
| 18 | Read-only discipline maintained | No code, database, configuration, infrastructure, service, or model change was made by this document or its preparation; no files modified except this deliverable | ✅ PASS |

**18/18 PASS.**

### 38.2 Final report

**What was reviewed.** Edition 1 (30 sections, ~58-table schema, 11 diagrams, Phase 0–8 roadmap) was re-read in full and re-audited against the five mandated areas: (A) standardized case number, (B) database schema, (C) API-to-database mapping, (D) Google Drive architecture, (E) decision register. The Master Request's case-number convention was validated component-by-component; the schema was audited table-by-table; every endpoint in §21 was re-derived from the schema; the zero-storage design was stress-tested against a ten-threat model and six failure scenarios; and every open question was re-examined.

**What was corrected (Edition 2).** 17 corrections, catalogued in §31.7 and §33.18: the case-code convention replaced throughout (old `NY-YYYY-NNNNN` → `91-SS-D-YYMMDD-CCCC-NAME`, max 62 chars, `VARCHAR(80)`); five new tables added (`auth_identities`, `case_number_sequences`, `case_status_history`, `case_pending_actions`, `refunds`); `cases.logical_code` replaced by `case_number` + decomposition columns; `drive_folders.slot_code` widened; ER diagram +5 relations; folder-tree, court-diagram, dashboard, and API-example sites updated; schema count ~58 → ~62; two residual `code` fields in §21.3 fixed; admin refund row now references `refunds`.

**What remains unresolved.** No technical unknowns block implementation. What remains are **founder decisions**: CD-1…CD-5 (case-number semantics — all carry safe working defaults), CD-6…CD-10 (gateway, geography, court taxonomy, ranking, firm model), and O-1…O-12 (model endpoint, pricing, DPDP scope, verification, channels, replica, MFA, and the rest). Each has a recommendation and a gate (§35.5); building to the recommendations is safe, and signing a different option is a bounded change except CD-7 option (b).

**Founder decisions needed (minimum to start).** Gate 0: sign CD-1…CD-5 (or accept the recommendations), O-9, O-2. Everything else can be decided at its phase gate without stalling the build.

**Development-readiness verdict.** **READY FOR DEVELOPMENT**, conditional on Gate 0 signatures. The document is internally consistent (18/18 QC), every table has an owner, every endpoint maps to real tables, every failure mode has a designed recovery, and every phase has a testable gate with rollback.

**Recommended first phase.** **Phase 0 — Foundations** (§37.1): deployable skeleton, CI/CD, secrets, synthetic data, and the O-1 model-endpoint capacity check. It is the only phase with no dependencies, and it de-risks every later phase (especially the model-endpoint decision that gates Phase 4).

**Exact next steps after approval:**
1. Founder signs Gate 0 (CD-1…CD-5, O-9, O-2) — one page, §35.1 + §35.5.
2. Team stands up the Phase 0 skeleton per §37.1 (repo layout, Docker Compose, CI, staging deploy).
3. Run the O-1 capacity probe on `agentia-max:45674` (3-message synthetic conversation, 50-request load sample) and record the result.
4. Freeze the case-number format (T1–T15 test suite written in Phase 0, executed in Phase 3).
5. Schedule Gate reviews at each phase entry per §35.5; no phase starts with an unsigned blocking decision.

**Status: awaiting founder approval. No implementation has been started, and none will begin until Gate 0 is signed.**
