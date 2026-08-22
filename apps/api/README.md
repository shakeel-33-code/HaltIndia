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

## Implemented domains

Milestone 2 provides provider-neutral identity, profile and owned-vehicle capabilities. Milestone 3 adds host-owned properties and typed parking listings. Milestone 4 adds public PostGIS parking discovery and deterministic vehicle compatibility. Milestone 5 adds reservable inventory units, property-local availability schedules, explicit availability exceptions and temporary database-protected holds.

Host supply/inventory endpoints include:

- `GET/POST /v1/me/properties`
- `GET/PATCH /v1/me/properties/{property_id}`
- listing lifecycle/media endpoints under `/v1/me/listings`
- `GET/POST /v1/me/listings/{listing_id}/inventory`
- `PUT /v1/me/inventory/{inventory_id}/availability`
- `POST /v1/me/inventory/{inventory_id}/exceptions`
- `DELETE /v1/me/inventory/{inventory_id}/exceptions/{exception_id}`

Public discovery/availability endpoints include:

- `GET /v1/search/parking/nearby`
- `GET /v1/search/parking/bounds`
- `GET /v1/search/parking/{listing_id}`
- `GET /v1/search/parking/{listing_id}/availability?starts_at=...&ends_at=...`

Only active-property parking listings that are both published and verification-approved are public. Availability timestamps must be timezone-aware. Recurring schedules are interpreted using the owning property's IANA timezone.

Authenticated traveller operations include:

- `GET /v1/me/vehicles/{vehicle_id}/compatibility/{listing_id}`
- `POST /v1/me/holds` with `X-Idempotency-Key`
- `GET /v1/me/holds/{hold_id}`
- `DELETE /v1/me/holds/{hold_id}`

Temporary holds last ten minutes by default. PostgreSQL range/exclusion constraints are the final overlap guard, so concurrent attempts for the same inventory/time cannot both commit. Expired active holds are transitioned before availability/conflict evaluation; no background worker or Valkey lock is required for correctness.

Confirmed booking, payment, pricing and checkout flows are not implemented by Milestone 5.

Production authentication remains fail-closed until a managed OIDC adapter is configured. For local-only fake identity instructions, see `docs/runbooks/local-development.md`.

The media endpoint registers validated metadata and a server-generated storage key only. It does not represent a completed object upload; presigned storage and media-security processing are later integrations.
