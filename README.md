# NomadGrid

NomadGrid is a location- and route-aware marketplace operating system for road travellers, developed in the `shakeel-33-code/HaltIndia` repository.

## Current milestone

**Milestone 10 — utilities, road services and freshness.** M0–M9 established the FastAPI/Next.js/PostgreSQL/PostGIS/Valkey platform, managed identity, host parking supply, geo discovery and vehicle fit, availability/holds/bookings, pricing/payments/refunds, booking-backed reviews/chat/notifications, secure media, verification freshness, request throttling and observability.

M10 adds typed traveller-service resources for water, sanitation, mechanics, fuel and emergency services. These resources use PostGIS location search, reviewed provenance, independent moderation/operational/seasonal state, deterministic category-specific freshness windows, explainable confidence and append-only moderated community observations.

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
    +-- parking listings -> lifecycle + verification revision
    |      +-- private media quarantine -> sanitize worker -> ready WebP
    +-- public parking search -> nearby + bounds + current verification only
    +-- compatibility -> compatible / incompatible / unknown
    +-- inventory -> availability -> shared PostgreSQL allocation
    |      +-- holds
    |      +-- bookings
    +-- pricing -> immutable booking price snapshot
    +-- payments -> provider order/capture/ledger/refunds/webhooks
    +-- reviews -> completed booking relationships
    +-- messaging -> private booking conversation/read state
    +-- route services -> water / sanitation / mechanic / fuel / emergency
    |      +-- PostGIS nearby discovery
    |      +-- provenance + freshness + confidence
    |      +-- moderated observations
    +-- PostgreSQL outbox -> notifications
    |      +-- Celery worker/beat -> Valkey coordination
    +-- platform rate limiting -> Valkey, fail-open on cache outage
    +-- OpenTelemetry -> optional private OTLP collector
    |
PostgreSQL + PostGIS <-- authoritative marketplace/trust/financial state

Valkey remains ephemeral coordination only.
```

### Authentication

NomadGrid does not implement passwords or custom access tokens. Local/test development may use the fake header authenticator; it is blocked outside non-production environments. Production uses `AUTH_MODE=oidc` with configured issuer, audience and HTTPS JWKS URL. JWT signature/issuer/audience/expiry and an RS256 algorithm allowlist are verified server-side. Email is persisted as verified contact data only when the provider explicitly asserts `email_verified=true`; email equality never links accounts.

### Supply verification freshness

A parking listing has `verification_revision` and `approved_revision`. Public discovery and publication require an approval for the current revision. Material listing edits, property address/location/timezone changes and ready-media additions/deletions invalidate prior approval, pause supply that could otherwise be public and supersede pending stale review cases. Existing confirmed bookings are not rewritten by later supply edits.

### Route-service freshness

Route-service moderation approval, operating state, seasonality, freshness and confidence are separate concepts. Approval records that the contribution passed review; it does not make the information perpetually current.

Approved services receive a server-calculated `freshness_expires_at`. Initial policy windows are 14 days for water/sanitation, 30 days for mechanics and 7 days for fuel/emergency services. Public nearby search defaults to fresh resources. Callers may explicitly request stale fallback resources, which remain labelled `stale` with the previous verification timestamp rather than being misrepresented as current.

Community confirmations and problem reports are append-only observations. They cannot directly overwrite authoritative public state; a moderator/admin must accept them. Confidence remains a small explainable `low/medium/high` value with a reason code derived from reviewed provenance rather than an opaque score.

### Media safety

Listing image bytes upload only to private quarantine storage. Upload completion creates durable PostgreSQL processing intent. Workers decode JPEG/PNG/WebP, enforce size/pixel limits, reject corrupt/unsupported images, strip metadata by re-encoding and create canonical WebP primary/thumbnail objects. Only sanitized `ready` media on currently approved/published supply is exposed publicly. Production uses a private S3-compatible bucket; the process-local adapter is non-production only.

### Transactions and async work

PostgreSQL remains authoritative for availability/allocation, booking, payment/ledger, reviews/messages, verification, route-service freshness/provenance and outbox/media-processing intent. Celery/Valkey schedules retryable notification/media work but a broker outage cannot invalidate committed marketplace state.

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

Selected M10 route-service endpoints:

- `POST /v1/me/route-services`
- `POST /v1/me/route-services/{service_id}/observations`
- `GET /v1/search/services/nearby`
- `GET /v1/search/services/{service_id}`
- `GET /v1/admin/route-services/review-queue`
- `POST /v1/admin/route-services/{service_id}/review`
- `GET /v1/admin/route-services/observation-review-queue`
- `POST /v1/admin/route-services/observations/{observation_id}/review`

Parking search, vehicle compatibility, inventory/availability, bookings, pricing/payments/refunds, reviews/chat/notifications and the secure M9 media APIs remain available.

## Production configuration

Production startup rejects development authentication, fake payments, local object storage, missing/insecure OIDC configuration, wildcard CORS and incomplete reviewed provider configuration. Secrets belong in deployment secret storage and must never be committed.

OpenTelemetry is opt-in through `OTEL_ENABLED` and a private OTLP endpoint. Telemetry must not capture bearer tokens, payment/webhook signatures, private booking messages, exact host addresses or provider/storage credentials.

Platform rate limiting uses Valkey and fails open with a structured warning if Valkey is unavailable; PostgreSQL domain constraints and booking-message-specific abuse controls remain independent.

## Quality

`make backend-check` runs Ruff, strict mypy and pytest. `make web-check` runs ESLint, TypeScript, component tests and the production Next.js build. CI additionally proves PostgreSQL/PostGIS behavior, M0–M10 integration regressions, route-service freshness/moderation rules, allocation/payment/communication invariants, secure media processing, `0010 -> 0009 -> 0010` migration compatibility, generated-client drift, Playwright and Docker worker/full-stack smoke.

GitHub workflow actions are pinned to immutable commit SHAs and the repository contract rejects future mutable remote Action references.

## Documentation

Architecture decisions: `docs/adr/`; system/domain docs: `docs/architecture/`; database: `docs/database/`; security: `docs/security/`; operations: `docs/runbooks/`; OSS provenance: `docs/oss-inventory.md`; durable AI-assisted build history: `docs/BUILD_LOG.md`.

M10 decisions are recorded in ADR-0028 through ADR-0030.

## Deferred beyond M10

The complete traveller/host/admin frontend, interactive maps and route-corridor discovery, offline trip packs, inclusive-stay resources, cloud/IaC deployment, live-payment commercial policies, payouts/tax/disputes, production email/SMS/push, KYC/incident tooling, reputation-weighted community signals and third-party POI/provider ingestion remain separate milestones.
