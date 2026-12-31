# Nyaya Platform

Legal-tech platform: citizens manage their cases with traceable AI assistance,
lawyers are discovered honestly, and **original documents never leave the user's
Google Drive** (zero-storage architecture).

- **Plans** (authoritative): [`docs/plans/`](docs/plans/)
  - `Nyaya_Complete_Implementation_Documentation.md` — build sequence, folder structure
  - `NAYA_SERVER_COMPLETE_SYSTEM_ARCHITECTURE.md` — schema, APIs, case-number spec, decision register
- **Build checklist**: [`PROGRESS.md`](PROGRESS.md) — every phase/feature with verification
- **Stack**: Python 3.12 · FastAPI · Pydantic v2 · SQLAlchemy 2.0 · Alembic · Celery 5 ·
  MySQL 8.4 (InnoDB, utf8mb4) · Redis 7 · React 19 + TypeScript + Vite · Tailwind/shadcn ·
  TanStack Query · Zustand · react-router v7 · i18next (en, ta)

## Repository layout

```
nyaya-platform/
├── public-nyaya/            # Launch product (Phases 0–8)
│   ├── backend/             # FastAPI API + Celery workers (app/core, app/db, app/modules, app/workers)
│   ├── frontend/            # React SPA — citizen + lawyer
│   ├── admin/               # Separate React admin console (built in Phase 7)
│   └── marketing/           # Static marketing site (no build step)
├── secure-transfer/         # Post-launch segment P9 — not built before Phase 8 gate
├── private-nyaya/           # Post-launch segment P10 (firm segment) — not built before Phase 8 gate
├── shared/                  # Code/data shared across segments
├── infrastructure/          # Terraform/compose extras, runbooks, monitoring
├── docs/                    # Plans, runbooks, ADRs
├── scripts/                 # Ops + seed scripts
├── .github/workflows/       # CI/CD
├── docker-compose.yml       # Local/dev stack: api, workers, mysql, redis (+ observability profile)
├── .env.example             # Environment template — copy to .env, never commit .env
└── PROGRESS.md              # Living build checklist
```

## Quickstart (development)

Prerequisites: Docker 24+, Python 3.12, Node 24 + pnpm.

```bash
cp .env.example .env          # fill in secrets
docker compose up -d mysql redis
cd public-nyaya/backend
python -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"
alembic upgrade head
uvicorn app.main:app --reload
```

Frontend:

```bash
cd public-nyaya/frontend
pnpm install
pnpm dev
```

Full stack (api + workers + DBs):

```bash
docker compose up --build
# observability (Prometheus + Grafana):
docker compose --profile observability up
```

## Testing

```bash
cd public-nyaya/backend
pytest -m "not integration"          # unit tests
pytest -m integration                # needs Docker (Testcontainers MySQL 8.4 + Redis 7)
```

## Conventions

- API: `/api/v1`, cookie auth, `Idempotency-Key` on POSTs, cursor pagination,
  envelope `{data, meta, error}` with stable machine codes, `X-Request-Id`.
- Git: one commit per feature, clear message (`feat(phase-N): ...`), push after each
  feature; phase tags `phase-N` after each phase gate.
- Never commit `.env`, keys, tokens, or passwords. See `PROGRESS.md` for the full
  workflow and decision register status.
