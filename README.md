# NomadGrid

NomadGrid is a location- and route-aware marketplace operating system for road travellers, developed in the `shakeel-33-code/HaltIndia` repository.

## Current milestone

**Milestone 11 — inclusive stays.** M0–M10 established the FastAPI/Next.js/PostgreSQL/PostGIS/Valkey platform, managed identity, verified parking supply, geo discovery, availability/allocations/bookings, pricing/payments/refunds, booking-backed communication/reviews/notifications, secure media, production trust controls and freshness-labelled traveller utilities/road services.

M11 adds typed household, remote-host, hotel and lodge accommodation while making the existing reservation substrate resource-neutral. Parking and stays retain separate typed domain rules but share one PostgreSQL-authoritative inventory/allocation, booking, payment, messaging and review foundation.

## Architecture

```text
Next.js Web
    |
REST /v1
    |
FastAPI modular monolith
    |
    +-- managed OIDC -> canonical identity -> roles/profiles/vehicles
    +-- properties -> exact PostGIS geography + IANA timezone
    |      |
    |      +-- parking listings -> typed constraints + revision verification
    |      +-- stay listings -> typed quality/policy + revision verification
    |                |
    |                +-- essential / comfort / managed / remote_host
    |
    +-- bookable resource registry (identity/context only)
    |      |
    |      +-- shared inventory -> availability/calendar -> allocation
    |                                      +-- holds
    |                                      +-- instant bookings
    |                                      +-- request bookings (tentative -> active)
    |
    +-- pricing -> immutable booking price snapshots
    +-- payments -> provider order/capture/ledger/refunds/webhooks
    +-- reviews -> completed booking relationships
    +-- messaging -> private booking conversations/read state
    +-- secure media -> private quarantine -> sanitize -> public/verification-only
    +-- route services -> water / sanitation / mechanic / fuel / emergency
    +-- PostgreSQL outbox -> notifications -> Celery/Valkey coordination
    +-- platform rate limiting -> Valkey
    +-- OpenTelemetry -> optional private OTLP collector
    |
PostgreSQL + PostGIS <-- authoritative marketplace/trust/financial state
```

`bookable_resources` is deliberately thin. Parking attributes stay in `parking_listings`; accommodation attributes stay in `stay_listings`. It exists only to let shared inventory and booking infrastructure resolve resource type, property, host and timezone without hard-coding parking joins.

## Inclusive-stay trust model

Supported stay types include private rooms, entire homes, homestays, remote households, hotel rooms and lodge rooms. Quality tiers are `essential`, `comfort`, `managed` and `remote_host`.

Every publishable stay must disclose and satisfy minimum access, sleeping-area, sanitation and privacy requirements. Higher/specialized tiers add explicit climate, professional-operation or remote-support requirements. Approval is revision-specific: material quality, property-location or ready-media changes invalidate historical approval and require review again.

Managed business verification stores decision state/audit references only; raw identity or registration documents are not required in core application tables.

## Household privacy

Residential and remote-host public discovery intentionally returns neighbourhood-scale approximate coordinates. Exact property address, exact coordinates and private arrival instructions are withheld before booking and are available only to the authenticated traveller on a confirmed stay booking.

Stay images use the hardened private-quarantine pipeline. Public APIs expose only sanitized `ready` media explicitly marked `public`; `verification_only` evidence remains private.

## Stay booking modes

`instant` stays use the existing active allocation -> pending payment -> confirmed path.

`request` stays start as `pending_host` with a **tentative** allocation. Tentative requests may coexist. Host acceptance attempts to promote one allocation to `active`; PostgreSQL's existing exclusion constraint remains the final arbiter of conflicting active occupancy. Declined or expired requests release their tentative allocation.

Parking continues to require an owned vehicle and compatibility evaluation. Stay bookings require guest count/capacity validation instead.

Stay prices are server-authoritative integer minor units billed by property-local calendar night. Cancellation terms are explicit numeric policy and are copied into the booking snapshot so later host policy changes cannot rewrite an existing traveller's terms.

## Selected M11 endpoints

- `POST /v1/me/properties/{property_id}/stays`
- `PUT /v1/me/stays/{stay_id}/quality`
- `PUT /v1/me/stays/{stay_id}/policies`
- `PUT /v1/me/stays/{stay_id}/pricing`
- `POST /v1/me/stays/{stay_id}/inventory`
- `PUT /v1/me/stay-inventory/{inventory_id}/calendar`
- `POST /v1/me/stays/{stay_id}/submit`
- `POST /v1/me/stays/{stay_id}/publish`
- `GET /v1/search/stays/nearby`
- `GET /v1/search/stays/{stay_id}`
- `GET /v1/search/stays/{stay_id}/availability`
- `GET /v1/search/stays/{stay_id}/media`
- `GET /v1/search/stays/{stay_id}/reviews`
- `POST /v1/me/host/bookings/{booking_id}/accept`
- `POST /v1/me/host/bookings/{booking_id}/decline`
- `GET /v1/me/bookings/{booking_id}/arrival`
- `GET /v1/me/bookings/{booking_id}/cancellation-quote`
- `POST /v1/me/bookings/{booking_id}/cancel-with-refund`

Existing parking, route-service, payment, review, messaging and notification APIs remain available.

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

## Production configuration and privacy

Production startup rejects development authentication, fake payments, local object storage, missing/insecure OIDC configuration, wildcard CORS and incomplete reviewed provider configuration. Secrets belong in deployment secret storage and must never be committed.

Telemetry must not capture bearer tokens, payment/webhook signatures, private booking messages, exact sensitive host addresses, arrival instructions or provider/storage credentials. Valkey remains ephemeral; PostgreSQL owns bookings, money, trust, route-service freshness, communication state and async intent.

## Quality

`make backend-check` runs Ruff, strict mypy and pytest. `make web-check` runs ESLint, TypeScript, component tests and the production Next.js build. CI additionally proves PostgreSQL/PostGIS behavior, M0–M11 integration regressions, allocation/payment/communication invariants, stay trust/privacy rules, `0011 -> 0010 -> 0011` migration compatibility, generated-client drift, Playwright and Docker worker/full-stack smoke.

GitHub workflow actions are pinned to immutable commit SHAs and the repository contract rejects future mutable remote Action references.

## Documentation

Architecture decisions: `docs/adr/`; system/domain docs: `docs/architecture/`; database: `docs/database/`; security: `docs/security/`; operations: `docs/runbooks/`; OSS provenance: `docs/oss-inventory.md`; durable AI-assisted build history: `docs/BUILD_LOG.md`.

M11 decisions are recorded in ADR-0031 through ADR-0034.

## Deferred beyond M11

Route-corridor planning and provider integration, offline trip packs, SOS/safety workflows, complete authenticated traveller/host/admin frontend applications, cloud/IaC deployment, production payouts/tax/dispute policy, production email/SMS/push, deeper KYC/incident tooling, channel-manager integrations and third-party accommodation/POI ingestion remain separate milestones.
