# NomadGrid

NomadGrid is a location- and route-aware marketplace operating system for road travellers, developed in the `shakeel-33-code/HaltIndia` repository.

## Current milestone

**Milestone 3 — properties and typed parking listings.** The repository now contains the FastAPI/Next.js/PostgreSQL/PostGIS/Valkey foundation, managed-auth boundary, identity/profile/vehicle domains, host-owned properties, typed parking listings, listing media metadata, verification review, and audit records.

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
    +-- properties -> authoritative PostGIS location
    +-- typed parking listings -> compatibility constraints
    +-- listing media metadata -> provider-neutral storage keys
    +-- verification review
    +-- audit records
    |
PostgreSQL + PostGIS  <-- authoritative state

Valkey remains ephemeral coordination only.
```

One NomadGrid user can activate multiple roles. Becoming a host does not create a second user identity. Properties are host-controlled physical places; parking listings are typed resources attached to those properties rather than one giant nullable listing model.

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

Implemented self-service capabilities include identity bootstrap/roles, profile and vehicle management, host property management, parking-listing lifecycle operations and listing-media metadata registration. Moderator/admin endpoints expose the listing review queue and approval/rejection actions.

Media registration does not upload bytes or claim that an object exists. NomadGrid generates the storage key; concrete presigned object-storage uploads, malware scanning and image processing remain intentionally deferred provider integrations.

See `docs/runbooks/local-development.md` before using the local development authenticator.

## Quality

`make backend-check` runs Ruff formatting/lint, mypy and pytest. `make web-check` runs ESLint, TypeScript, component tests and the production Next.js build. CI additionally exercises PostgreSQL/PostGIS migrations, identity/profile/vehicle and supply-domain integration behavior, generated API-contract drift and Dockerized services.

## Documentation

Architecture decisions: `docs/adr/`; system overview: `docs/architecture/system-overview.md`; API conventions: `docs/api/conventions.md`; database: `docs/database/`; security: `docs/security/`; runbooks: `docs/runbooks/`; OSS provenance: `docs/oss-inventory.md`; AI build history: `docs/BUILD_LOG.md`.

## Security

Never commit secrets. `.env` is ignored and `.env.example` contains local placeholders only. NomadGrid does not implement a custom password or token protocol; authorization remains application-owned while authentication is delegated to a managed identity provider. Cross-user property/listing access uses ownership checks and not-found semantics to avoid leaking private resource existence.
