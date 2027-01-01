# NYAYALIB — public frontend

Citizen/lawyer web experience for the first release (arch §19: shared shell,
authentication & consent, then Drive/cases/AI in later phases).

Stack: React 19 + TypeScript + Vite, TanStack Query, zustand, react-router v7,
i18next (en, ta).

## Develop

```bash
pnpm install
pnpm dev
```

The dev server proxies `/api/*` to the backend so the SPA uses same-origin
cookie auth (`nl_session` is HttpOnly + SameSite=Lax). The proxy target is
`NYAYA_API_URL`, defaulting to `http://localhost:8010` (the compose stack
serves the API on `${NYAYA_API_PORT:-8000}`; on this machine port 8000 is
occupied by an unrelated service, so the stack runs on 8010):

```bash
NYAYA_API_URL=http://localhost:8010 pnpm dev
```

## API client

Request-body types are generated from the backend's OpenAPI spec:

1. Refresh the spec (from `public-nyaya/backend`, with the venv):

   ```bash
   python -c "import json; from app.main import app; \
     json.dump(app.openapi(), open('../frontend/openapi.json','w'), indent=2)"
   ```

2. Regenerate `src/api/schema.d.ts`:

   ```bash
   pnpm gen:api
   ```

The generator (`scripts/gen-api.mjs`) is a small pure-JS emitter: the
scaffold's TypeScript 7 native API is incompatible with
`openapi-typescript@7`, so we avoid that dependency entirely.

Response-body types live in `src/api/types.ts` and are maintained by hand
against the architecture doc's response contracts (§21.1/§21.2), since the
backend returns plain dicts.

## Scripts

| Command         | What it does                                        |
| --------------- | --------------------------------------------------- |
| `pnpm dev`      | Vite dev server with the `/api` proxy               |
| `pnpm build`    | Type-check (`tsc -b`) + production build to `dist/` |
| `pnpm lint`     | oxlint                                              |
| `pnpm gen:api`  | Regenerate `src/api/schema.d.ts` from `openapi.json` |
| `pnpm preview`  | Serve the production build locally                  |

## Notes

- The current terms version is carried as `TERMS_VERSION` in
  `src/api/client.ts` (seeded `system_settings.terms_current_version`,
  arch §8.8.2). There is no public endpoint exposing it in Phase 1; an
  outdated acceptance is rejected by the API with 422 `auth.terms_outdated`,
  which the register screen surfaces.
- Profile home state/city/locality are not editable in the Phase 1 UI: there
  is no public gazetteer lookup endpoint yet (the API still validates and
  persists them once one exists).
- The admin app (`public-nyaya/admin`, with mandatory-MFA login) is a Phase 7
  deliverable and intentionally absent here.
