# Nyaya backend

FastAPI API + Celery workers. See the root [README](../../README.md) and
[`PROGRESS.md`](../../PROGRESS.md) for the overall plan.

## Layout

- `app/core` — config, logging, errors, request context
- `app/db` — SQLAlchemy models + session (Alembic in `alembic/`)
- `app/modules` — API routers, one per architecture §21 group
- `app/workers` — Celery app, queues `extract`/`ai`/`sync`/`default`
- `tests` — unit + integration (Testcontainers)

## Develop

```bash
python -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"
alembic upgrade head
uvicorn app.main:app --reload
pytest -m "not integration"
```
