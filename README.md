# NomadGrid

NomadGrid is a location- and route-aware marketplace operating system for road travellers, developed in the `shakeel-33-code/HaltIndia` repository.

## Current milestone

**Milestone 9 — production trust and security foundation.** M0–M8 established the FastAPI/Next.js/PostgreSQL/PostGIS/Valkey platform, identity/profile/vehicle domains, host supply, geo search and vehicle fit, inventory/availability/holds, durable bookings, pricing/payments/refunds, booking-backed reviews, private booking chat, transactional outbox and in-app notifications. M9 hardens the trust boundaries required before building the complete marketplace frontend.

M9 adds standards-based managed OIDC/JWKS bearer-token verification, verified-email semantics, revision-bound listing verification, secure private-quarantine image uploads with sanitized WebP outputs, durable media-processing jobs, Valkey-backed platform request throttling, OpenTelemetry/OTLP instrumentation, fail-closed production configuration validation, and immutable GitHub Actions references.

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
    +-- public geo search -> nearby + bounds + current verification only
    +-- compatibility -> compatible / incompatible / unknown
    +-- inventory -> availability -> shared PostgreSQL allocation
    |      +-- holds
    |      +-- bookings
    +-- pricing -> immutable booking price snapshot
    +-- payments -> provider order/capture/ledger/refunds/webhooks
    +-- reviews -> completed booking relationships
    +-- messaging -> private booking conversation/read state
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

### Verification freshness

A listing has `verification_revision` and `approved_revision`. Public discovery and publication require an approval for the current revision. Material listing edits, property address/location/timezone changes and ready-media additions/deletions invalidate prior approval, pause supply that could otherwise be public and supersede pending stale review cases. Existing confirmed bookings are not rewritten by later supply edits.

### Media safety

Listing image bytes upload only to private quarantine storage. Upload completion creates durable PostgreSQL processing intent. Workers decode JPEG/PNG/WebP, enforce size/pixel limits, reject corrupt/unsupported images, strip metadata by re-encoding and create canonical WebP primary/thumbnail objects. Only sanitized `ready` media on currently approved/published supply is exposed publicly. Production uses a private S3-compatible bucket; the process-local adapter is non-production only.

### Transactions and async work

PostgreSQL remains authoritative for availability/allocation, booking, payment/ledger, reviews/messages, verification and outbox/media-processing intent. Celery/Valkey schedules retryable notification/media work but a broker outage cannot invalidate a committed marketplace transaction.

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

Selected implemented endpoints include parking nearby/bounds/detail search, vehicle compatibility, inventory/availability, holds/bookings, pricing/payment/refunds/webhooks, booking reviews/chat/notifications, and the M9 media flow:

- `POST /v1/me/listings/{listing_id}/media/uploads`
- `POST /v1/me/listings/{listing_id}/media/{media_id}/complete`
- `GET /v1/me/listings/{listing_id}/media`
- `DELETE /v1/me/listings/{listing_id}/media/{media_id}`
- `GET /v1/search/parking/{listing_id}/media`

The earlier metadata-only listing-media registration endpoint is deprecated and rejects use; clients must use the secure upload flow.

## Production configuration

Production startup rejects development authentication, fake payments, local object storage, missing/insecure OIDC configuration, wildcard CORS and incomplete reviewed provider configuration. Secrets belong in deployment secret storage and must never be committed.

OpenTelemetry is opt-in through `OTEL_ENABLED` and a private OTLP endpoint. Telemetry must not capture bearer tokens, payment/webhook signatures, private booking messages, exact host addresses or provider/storage credentials.

Platform rate limiting uses Valkey and fails open with a structured warning if Valkey is unavailable; PostgreSQL domain constraints and booking-message-specific abuse controls remain independent.

## Quality

`make backend-check` runs Ruff, strict mypy and pytest. `make web-check` runs ESLint, TypeScript, component tests and the production Next.js build. CI additionally proves PostgreSQL/PostGIS behavior, M0–M9 integration regressions, allocation/payment/communication invariants, verification freshness, secure media processing, `0009 -> 0008 -> 0009` migration compatibility, generated-client drift, Playwright and Docker worker/full-stack smoke.

GitHub workflow actions are pinned to immutable commit SHAs and the repository contract rejects future mutable remote Action references.

## Documentation

Architecture decisions: `docs/adr/`; system/domain docs: `docs/architecture/`; database: `docs/database/`; security: `docs/security/`; operations: `docs/runbooks/`; OSS provenance: `docs/oss-inventory.md`; durable AI-assisted build history: `docs/BUILD_LOG.md`.

M9 runbooks include `managed-oidc.md`, `media-processing.md` and `observability.md`.

## Deferred beyond M9

The complete traveller/host/admin frontend, interactive maps and route-corridor discovery, cloud/IaC deployment, live-payment commercial policies, payouts/tax/disputes, production email/SMS/push, KYC/incident tooling and additional stay/utility/road-service resource domains remain separate milestones.
