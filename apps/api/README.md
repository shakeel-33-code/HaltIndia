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

Milestone 2 provides provider-neutral identity, profile and owned-vehicle capabilities. Milestone 3 adds host-owned properties and typed parking listings. Milestone 4 adds public PostGIS parking discovery and authenticated deterministic vehicle compatibility.

Host supply endpoints include:

- `GET/POST /v1/me/properties`
- `GET/PATCH /v1/me/properties/{property_id}`
- `POST /v1/me/properties/{property_id}/listings`
- `GET /v1/me/listings`
- `GET/PATCH /v1/me/listings/{listing_id}`
- `POST /v1/me/listings/{listing_id}/submit`
- `POST /v1/me/listings/{listing_id}/publish`
- `POST /v1/me/listings/{listing_id}/pause`
- `POST /v1/me/listings/{listing_id}/media`

Public search endpoints:

- `GET /v1/search/parking/nearby`
- `GET /v1/search/parking/bounds`
- `GET /v1/search/parking/{listing_id}`

Only active-property parking listings that are both published and verification-approved are public. Pre-booking search intentionally omits exact street addresses and coarsens coordinates. Nearby search is capped at 100 km and uses cursor pagination.

Authenticated compatibility endpoint:

- `GET /v1/me/vehicles/{vehicle_id}/compatibility/{listing_id}`

Compatibility is a deterministic hard-constraint calculation. Missing safety data returns `unknown`; it is never treated as unlimited capacity. Vehicle ownership is enforced before compatibility data is evaluated.

Moderator/admin review endpoints include the listing review queue plus approve/reject actions under `/v1/admin/listings`.

Production authentication is intentionally fail-closed until a managed OIDC adapter is configured. For local-only fake identity instructions, see `docs/runbooks/local-development.md`. Do not use development authentication headers as a staging or production authentication mechanism.

The media endpoint registers validated metadata and a server-generated storage key only. It does not represent a completed object upload; presigned storage and media-security processing are later integrations.
