# NomadGrid API

The runtime entry point is `nomadgrid.app:app`; implementation code lives under `backend/src/nomadgrid` so domain modules remain independent of deployment packaging.

## Local

```bash
cd backend
uv sync --frozen
uv run alembic upgrade head
uv run uvicorn nomadgrid.app:app --reload
```

Operational endpoints: `/health/live`, `/health/ready`. Public versioned API begins at `/v1`.

## Milestone 2 domains

The API now exposes provider-neutral identity, profile and owned-vehicle capabilities:

- `POST /v1/me/bootstrap`
- `GET /v1/me`
- `POST /v1/me/roles`
- `GET/PATCH /v1/me/profile`
- `GET/POST /v1/me/vehicles`
- `GET/PATCH/DELETE /v1/me/vehicles/{vehicle_id}`

Production authentication is intentionally fail-closed until a managed OIDC adapter is configured. For local-only fake identity instructions, see `docs/runbooks/local-development.md`.

Do not use the local development authentication headers as a staging or production authentication mechanism.
