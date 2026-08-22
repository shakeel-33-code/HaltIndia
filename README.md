# NomadGrid

NomadGrid is a location- and route-aware marketplace operating system for road travellers, developed in the `shakeel-33-code/HaltIndia` repository.

## Current milestone

**Milestone 4 — geospatial parking search and vehicle compatibility.** The repository now contains the FastAPI/Next.js/PostgreSQL/PostGIS/Valkey foundation, managed-auth boundary, identity/profile/vehicle domains, host-owned properties, typed parking listings, verification review, public PostGIS search, and deterministic vehicle-fit evaluation.

A concrete production OIDC vendor is intentionally not selected yet. Production authentication therefore fails closed until a managed-provider adapter is configured. Local/test development can use the documented fake identity adapter; it is blocked outside non-production environments.

## Architecture

```text
Next.js Web
    |
REST /v1
    |
FastAPI modular monolith
    |
    +-- identity / profiles / vehicles
    +-- properties -> authoritative PostGIS geography
    +-- typed parking listings -> hard physical constraints
    +-- verification review
    +-- public geo search -> nearby + bounding box
    +-- compatibility -> compatible / incompatible / unknown
    +-- audit records
    |
PostgreSQL + PostGIS  <-- authoritative state

Valkey remains ephemeral coordination only.
```

Public parking discovery exposes only active-property listings that are both `published` and verification `approved`. Pre-booking search returns city/region plus deliberately coarsened coordinates rather than the property's exact address. Nearby results are ordered deterministically by distance then listing ID and use cursor pagination. Bounding-box search is intended for map viewports and also uses cursor pagination.

Vehicle compatibility is deterministic and conservative. Missing safety-critical vehicle or parking dimensions produce `unknown`, never an assumption of unlimited clearance. Any exceeded hard constraint produces `incompatible`; only fully-known passing constraints produce `compatible`.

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

Milestone 4 search endpoints include:

- `GET /v1/search/parking/nearby`
- `GET /v1/search/parking/bounds`
- `GET /v1/search/parking/{listing_id}`
- `GET /v1/me/vehicles/{vehicle_id}/compatibility/{listing_id}`

The generated TypeScript client now supports typed OpenAPI query parameters in addition to the existing path/body operations.

See `docs/runbooks/local-development.md` before using the local development authenticator.

## Quality

`make backend-check` runs Ruff formatting/lint, mypy and pytest. `make web-check` runs ESLint, TypeScript, component tests and the production Next.js build. CI additionally exercises PostgreSQL/PostGIS search behavior, identity/profile/vehicle and supply-domain regression behavior, compatibility edge cases, generated API-contract drift and Dockerized services.

## Documentation

Architecture decisions: `docs/adr/`; system overview: `docs/architecture/system-overview.md`; API conventions: `docs/api/conventions.md`; database: `docs/database/`; security: `docs/security/`; runbooks: `docs/runbooks/`; OSS provenance: `docs/oss-inventory.md`; AI build history: `docs/BUILD_LOG.md`.

## Security

Never commit secrets. `.env` is ignored and `.env.example` contains local placeholders only. NomadGrid does not implement a custom password or token protocol; authorization remains application-owned while authentication is delegated to a managed identity provider. Public search never exposes draft/unapproved listings or a host's exact street address. Vehicle compatibility endpoints scope the vehicle to the authenticated owner.
