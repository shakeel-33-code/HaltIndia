# NomadGrid API

The runtime entry point is `nomadgrid.app:app`; implementation code lives under `backend/src/nomadgrid`. PostgreSQL/PostGIS remains authoritative for marketplace, allocation, financial, trust and async-intent state; Valkey is ephemeral coordination only.

## Local development

Use the root quick-start and `docs/runbooks/local-development.md`.

```bash
cd backend
uv sync --frozen
uv run alembic upgrade head
uv run uvicorn nomadgrid.app:app --reload
```

Local/test environments may use development identity and deterministic fake payment/notification/object-storage adapters. Production validation rejects those development trust boundaries.

## Managed identity and trust

Production authentication uses standards-based OIDC/JWKS. Only provider-verified email is persisted as verified contact data and email is never an implicit account-link key.

Parking and stay approvals are revision-specific. Material verified facts, property location/timezone and ready-media changes invalidate historical approval. Secure media always enters private quarantine and is decoded/re-encoded before public use.

## Shared bookable-resource substrate

Milestone 11 introduces a thin `bookable_resources` registry for integration identity/context. It is not a generic marketplace JSON model. Parking remains typed in `parking_listings`; accommodation remains typed in `stay_listings`.

Shared inventory references the registry, allowing one availability/allocation/booking/payment/messaging/review stack to support both domains. PostgreSQL's active-allocation exclusion constraint remains the final double-booking arbiter.

Parking bookings still require an owned vehicle and compatibility evaluation. Stay bookings require guest count and capacity validation instead.

## Inclusive stays

Stay types:

- `private_room`
- `entire_home`
- `homestay`
- `remote_household`
- `hotel_room`
- `lodge_room`

Quality tiers are `essential`, `comfort`, `managed` and `remote_host`. Minimum hygiene/access/facility disclosure is mandatory; specialized tiers add typed requirements. Managed-business verification stores decision state/audit metadata rather than raw identity documents.

Host APIs include:

- `POST /v1/me/properties/{property_id}/stays`
- `GET /v1/me/stays`
- `GET/PATCH /v1/me/stays/{stay_id}`
- `PUT /v1/me/stays/{stay_id}/quality`
- `PUT /v1/me/stays/{stay_id}/policies`
- `PUT /v1/me/stays/{stay_id}/pricing`
- `POST/GET /v1/me/stays/{stay_id}/inventory`
- `PUT /v1/me/stay-inventory/{inventory_id}/calendar`
- `POST /v1/me/stays/{stay_id}/submit`
- `POST /v1/me/stays/{stay_id}/publish`
- `POST /v1/me/stays/{stay_id}/pause`

Public APIs include:

- `GET /v1/search/stays/nearby`
- `GET /v1/search/stays/{stay_id}`
- `GET /v1/search/stays/{stay_id}/availability`
- `GET /v1/search/stays/{stay_id}/media`
- `GET /v1/search/stays/{stay_id}/reviews`

Residential/remote public coordinates are intentionally coarsened. Exact address and arrival instructions are available only at `GET /v1/me/bookings/{booking_id}/arrival` for the authenticated traveller after booking confirmation.

## Stay booking modes

`instant` stays enter the existing active allocation -> `pending_payment` -> captured payment -> `confirmed` path.

`request` stays enter `pending_host` with a tentative allocation. Tentative requests may coexist. Host acceptance promotes one allocation to active; conflicting acceptance fails against PostgreSQL allocation integrity. Host decline or request expiry releases the tentative allocation.

Host request endpoints:

- `POST /v1/me/host/bookings/{booking_id}/accept`
- `POST /v1/me/host/bookings/{booking_id}/decline`

Shared booking list/get endpoints expose `resource_id` and `resource_type` so clients can render parking/stay behavior explicitly.

## Stay pricing and cancellation

Accommodation pricing uses integer minor units and property-local calendar nights. The immutable booking price snapshot carries resource identity/type. Cancellation policy is stored as explicit numeric terms and copied into `stay_booking_snapshots` at booking creation.

- `GET /v1/me/bookings/{booking_id}/cancellation-quote`
- `POST /v1/me/bookings/{booking_id}/cancel-with-refund`

A processed stay-cancellation refund cancels the reservation and releases its allocation even when policy permits only a partial refund. Generic partial goodwill refunds retain their existing behavior.

## Secure stay media

Stay media reuses the M9 private-quarantine pipeline:

- `POST /v1/me/stays/{stay_id}/media/uploads`
- `POST /v1/me/stays/{stay_id}/media/{media_id}/complete`
- `GET /v1/me/stays/{stay_id}/media`
- `DELETE /v1/me/stays/{stay_id}/media/{media_id}`

Media is explicitly `public` or `verification_only`. Only sanitized ready public media is returned to public stay APIs.

## Route-service freshness

M10 route services for water, sanitation, mechanics, fuel and emergency resources remain separate typed domains. Freshness is timestamp-derived, reviewed observations are append-oriented evidence, and third-party POI ingestion remains subject to separate licensing/provenance review.

## Payments, messaging, reviews and notifications

NomadGrid never trusts client-supplied payable money. Payment confirmation requires verified captured-provider evidence matching server snapshots. Financial ledger entries remain append-only.

Booking messaging now resolves participants through the shared resource/property relationship and remains confirmed-booking-only. Message bodies are not copied into audit/outbox/notification payloads.

Traveller reviews remain completed-booking-backed. A first completed stay review creates one human quality-follow-up case; it does not automatically suspend a host based on rating alone.

## Production security and observability

Valkey-backed platform throttling fails open on cache outage while PostgreSQL domain invariants continue to enforce correctness. OpenTelemetry is optional and must not capture bearer tokens, provider signatures/secrets, private messages, exact household addresses or arrival instructions.

## Quality

Run `make backend-check`. CI migrates PostgreSQL/PostGIS to `0011`, executes M0–M11 regressions, proves `0011 -> 0010 -> 0011`, regenerates OpenAPI/TypeScript artifacts with zero drift, and runs web, Playwright, Celery worker/beat and Docker smoke checks. Normal acceptance CI remains read-only.
