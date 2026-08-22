# NomadGrid

NomadGrid is a location- and route-aware marketplace operating system for road travellers, developed in the `shakeel-33-code/HaltIndia` repository.

## Current milestone

**Milestone 5 — inventory, availability and temporary holds.** The repository contains the FastAPI/Next.js/PostgreSQL/PostGIS/Valkey foundation, managed-auth boundary, identity/profile/vehicle domains, host-owned properties, typed parking listings, verification review, public PostGIS search, deterministic vehicle-fit evaluation, inventory units, timezone-aware availability and database-protected temporary holds.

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
    +-- properties -> authoritative PostGIS geography + IANA timezone
    +-- typed parking listings -> hard physical constraints
    +-- verification review
    +-- public geo search -> nearby + bounding box
    +-- compatibility -> compatible / incompatible / unknown
    +-- inventory -> units + local recurring availability + exceptions
    +-- temporary holds -> idempotency + PostgreSQL range exclusion
    +-- audit records
    |
PostgreSQL + PostGIS  <-- authoritative state

Valkey remains ephemeral coordination only.
```

Public parking discovery exposes only active-property listings that are both `published` and verification `approved`. Pre-booking search returns city/region plus deliberately coarsened coordinates rather than the property's exact address. Vehicle compatibility remains deterministic and conservative: unknown hard-constraint data produces `unknown`, not an assumption of unlimited clearance.

Inventory is separate from listing identity. A listing may own one or many inventory units. Weekly availability rules are interpreted in the property's IANA timezone and explicit availability exceptions can close or open particular absolute periods. Temporary holds default to ten minutes and are protected by a PostgreSQL `tstzrange` GiST exclusion constraint so two overlapping active holds for the same inventory unit cannot both commit. Correctness does not rely on Valkey or a background worker.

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

Implemented discovery/inventory endpoints include:

- `GET /v1/search/parking/nearby`
- `GET /v1/search/parking/bounds`
- `GET /v1/search/parking/{listing_id}`
- `GET /v1/me/vehicles/{vehicle_id}/compatibility/{listing_id}`
- `GET/POST /v1/me/listings/{listing_id}/inventory`
- `PUT /v1/me/inventory/{inventory_id}/availability`
- `POST/DELETE /v1/me/inventory/{inventory_id}/exceptions/...`
- `GET /v1/search/parking/{listing_id}/availability`
- `POST /v1/me/holds`
- `GET/DELETE /v1/me/holds/{hold_id}`

Hold creation requires `X-Idempotency-Key`. Confirmed bookings and payments are intentionally not part of Milestone 5.

See `docs/runbooks/local-development.md` before using the local development authenticator.

## Quality

`make backend-check` runs Ruff formatting/lint, mypy and pytest. `make web-check` runs ESLint, TypeScript, component tests and the production Next.js build. CI additionally exercises PostgreSQL/PostGIS search behavior, identity/profile/vehicle and supply-domain regressions, availability behavior, a 50-way overlapping allocation race, migration rollback/re-upgrade, generated API-contract drift and Dockerized services.

## Documentation

Architecture decisions: `docs/adr/`; system overview: `docs/architecture/system-overview.md`; API conventions: `docs/api/conventions.md`; database: `docs/database/`; security: `docs/security/`; runbooks: `docs/runbooks/`; OSS provenance: `docs/oss-inventory.md`; AI build history: `docs/BUILD_LOG.md`.

## Security

Never commit secrets. `.env` is ignored and `.env.example` contains local placeholders only. NomadGrid does not implement a custom password or token protocol; authorization remains application-owned while authentication is delegated to a managed identity provider. Public search never exposes draft/unapproved listings or a host's exact street address. Vehicle compatibility endpoints scope the vehicle to the authenticated owner. Host inventory changes and traveller holds are ownership-scoped, and PostgreSQL is the final arbiter of overlapping allocations.
