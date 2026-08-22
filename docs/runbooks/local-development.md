# Local development

Prerequisites: Python 3.13, uv, Node 22, pnpm 11 through Corepack, Docker Compose.

```bash
cp .env.example .env
make doctor
make infra-up
make backend-sync
make migrate
make api-client
make web-install
```

Run API: `cd backend && uv run uvicorn nomadgrid.app:app --reload`.
Run web: `corepack pnpm --filter @nomadgrid/web dev`.

Checks: `make backend-check`, `make web-check`, `make check`.

Never use production credentials locally.
