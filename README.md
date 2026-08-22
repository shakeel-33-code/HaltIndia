# NomadGrid

NomadGrid is a location- and route-aware marketplace operating system for road travellers, developed in the `shakeel-33-code/HaltIndia` repository.

## Current milestone

**Milestone 2 — identity, profiles and vehicles.** The repository contains the Milestone 1 FastAPI/Next.js/PostgreSQL/PostGIS/Valkey foundation plus the first real domain model: provider-managed identity mapping, one account with multiple NomadGrid roles, traveller profiles, owned vehicle profiles and append-only audit records.

A concrete production OIDC vendor is intentionally not selected yet. Production authentication therefore fails closed until a managed-provider adapter is configured. Local/test development can use the documented fake identity adapter; it is blocked outside non-production environments.

## Architecture

```text
Next.js Web
    |
REST /v1
    |
FastAPI modular monolith
    |
    +-- identity -> external managed auth subject mapping
    +-- profiles
    +-- vehicles
    +-- audit records
    |
PostgreSQL + PostGIS  <-- authoritative state

Valkey remains ephemeral coordination only.
```

One NomadGrid user can activate multiple roles. Becoming a host does not create a second user identity.

## Quick start

```bash
cp .env.example .env
make doctor
make infra-up
make backend-sync
make migrate
make api-client
make web-install
```

API: `cd backend && uv run uvicorn nomadgrid.app:app --reload`
Web: `corepack pnpm --filter @nomadgrid/web dev`

Operational endpoints: `/health/live`, `/health/ready`. Versioned APIs begin at `/v1`.

Milestone 2 self-service endpoints include:

- `POST /v1/me/bootstrap`
- `GET /v1/me`
- `POST /v1/me/roles`
- `GET/PATCH /v1/me/profile`
- `GET/POST /v1/me/vehicles`
- `GET/PATCH/DELETE /v1/me/vehicles/{vehicle_id}`

See `docs/runbooks/local-development.md` before using the local development authenticator.

## Quality

`make backend-check` runs Ruff formatting/lint, mypy and pytest. `make web-check` runs ESLint, TypeScript, component tests and the production Next.js build. CI additionally exercises PostgreSQL/PostGIS migrations, identity/profile/vehicle integration behavior, generated API-contract drift and Dockerized services.

## Documentation

Architecture decisions: `docs/adr/`; system overview: `docs/architecture/system-overview.md`; API conventions: `docs/api/conventions.md`; database: `docs/database/`; security: `docs/security/`; runbooks: `docs/runbooks/`; OSS provenance: `docs/oss-inventory.md`; AI build history: `docs/BUILD_LOG.md`.

## Security

Never commit secrets. `.env` is ignored and `.env.example` contains local placeholders only. NomadGrid does not implement a custom password or token protocol; authorization remains application-owned while authentication is delegated to a managed identity provider.
