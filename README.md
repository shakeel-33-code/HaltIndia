# NomadGrid

NomadGrid is a location- and route-aware marketplace operating system for road travellers, developed in the `shakeel-33-code/HaltIndia` repository.

## Current milestone

**Milestone 7 — pricing, payment sandbox, ledger, signed webhooks and refunds.** The repository now contains the FastAPI/Next.js/PostgreSQL/PostGIS/Valkey foundation, managed-auth boundary, identity/profile/vehicle domains, host-owned properties, typed parking listings, verification review, public PostGIS search, deterministic vehicle-fit evaluation, inventory units, timezone-aware availability, database-protected temporary holds, durable bookings, and a provider-neutral payment foundation.

A concrete production OIDC vendor is intentionally not selected yet. Production authentication therefore fails closed until a managed-provider adapter is configured. Local/test development can use the documented fake identity adapter; it is blocked outside non-production environments.

Payments use a provider-neutral `PaymentProvider` protocol. Local/test runs use a deterministic fake provider. Razorpay Test Mode is supported through a direct `httpx` adapter without adding a provider SDK. Production provider secrets belong in deployment secret storage and must never be committed.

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
    +-- shared allocations -> PostgreSQL range exclusion
    |      +-- temporary holds
    |      +-- bookings
    +-- pricing -> typed listing rates + immutable booking snapshot
    +-- payments -> provider order + captured transaction + immutable ledger
    |      +-- signed/deduplicated webhooks
    |      +-- refund foundation
    +-- audit records
    |
PostgreSQL + PostGIS  <-- authoritative state

Valkey remains ephemeral coordination only.
```

Public parking discovery exposes only active-property listings that are both `published` and verification `approved`. Pre-booking search returns city/region plus deliberately coarsened coordinates rather than the property's exact address. Vehicle compatibility remains deterministic and conservative: unknown hard-constraint data produces `unknown`, not an assumption of unlimited clearance.

Inventory is separate from listing identity. A listing may own one or many inventory units. Weekly availability rules are interpreted in the property's IANA timezone and explicit availability exceptions can close or open particular absolute periods. `inventory_allocations` is the single database-authoritative occupancy layer for temporary holds and bookings; its half-open `tstzrange` exclusion constraint prevents overlapping active allocations.

Payments never trust client-supplied money. A host configures typed pricing in integer minor units. Payment-order creation freezes a booking price snapshot before contacting the provider. A booking moves from `pending_payment` to `confirmed` only after server-side validation of a captured provider payment with the expected order, amount and currency. Webhook signatures are checked against the raw body before JSON parsing, provider event IDs are deduplicated, and captured/refunded financial effects are appended to a database-immutable ledger.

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

Selected implemented endpoints include:

- `GET /v1/search/parking/nearby`
- `GET /v1/search/parking/bounds`
- `GET /v1/search/parking/{listing_id}`
- `GET /v1/me/vehicles/{vehicle_id}/compatibility/{listing_id}`
- `GET/POST /v1/me/listings/{listing_id}/inventory`
- `PUT /v1/me/inventory/{inventory_id}/availability`
- `GET /v1/search/parking/{listing_id}/availability`
- `POST /v1/me/holds`
- `POST/GET /v1/me/bookings`
- `GET/PUT /v1/me/listings/{listing_id}/pricing`
- `POST/GET /v1/me/bookings/{booking_id}/payment-order`
- `POST /v1/me/payment-orders/{payment_order_id}/verify-checkout`
- `POST/GET /v1/me/bookings/{booking_id}/refunds`
- `POST /v1/payments/webhooks/{provider_name}`
- `GET /v1/admin/payments/reconciliation/{booking_id}`

Hold, booking, payment-order and refund creation use idempotency keys where applicable. Payment capture can confirm a booking; full processed refund cancels it and releases the shared allocation. Sophisticated cancellation policy, payouts, commissions, invoices, chargebacks and the user-facing checkout experience remain outside Milestone 7.

See `docs/runbooks/local-development.md` before using the local development authenticator or payment fake.

## Quality

`make backend-check` runs Ruff formatting/lint, mypy and pytest. `make web-check` runs ESLint, TypeScript, component tests and the production Next.js build. CI additionally exercises PostgreSQL/PostGIS behavior, all prior domain regressions, availability and allocation concurrency, hold-to-booking conversion, pricing calculations, payment signatures, captured-payment confirmation, webhook deduplication, refund behavior, migration rollback/re-upgrade, generated API-contract drift and Dockerized services.

## Documentation

Architecture decisions: `docs/adr/`; system overview: `docs/architecture/system-overview.md`; API conventions: `docs/api/conventions.md`; database: `docs/database/`; security: `docs/security/`; runbooks: `docs/runbooks/`; OSS provenance: `docs/oss-inventory.md`; AI build history: `docs/BUILD_LOG.md`.

## Security

Never commit secrets. `.env` is ignored and `.env.example` contains local placeholders only. NomadGrid does not implement a custom password or token protocol; authorization remains application-owned while authentication is delegated to a managed identity provider. Public search never exposes draft/unapproved listings or a host's exact street address. Vehicle compatibility endpoints scope the vehicle to the authenticated owner. Host inventory changes, traveller holds, bookings, payment orders and refunds are ownership-scoped. NomadGrid does not store card numbers, CVV, UPI credentials or provider secrets in domain tables. PostgreSQL is the final arbiter of overlapping allocations and authoritative financial state.
