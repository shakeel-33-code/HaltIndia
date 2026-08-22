# NomadGrid API

The runtime entry point is `nomadgrid.app:app`; implementation code lives under `backend/src/nomadgrid` so domain modules remain independent of deployment packaging.

## Local development

Use the root quick-start and `docs/runbooks/local-development.md`. Local/test environments may use the development identity adapter and deterministic fake payment/notification/object-storage providers. Production configuration fails closed if those development trust boundaries are selected.

```bash
cd backend
uv sync --frozen
uv run alembic upgrade head
uv run uvicorn nomadgrid.app:app --reload
```

## Managed OIDC

Production authentication uses `AUTH_MODE=oidc` with `OIDC_ISSUER`, `OIDC_AUDIENCE` and an HTTPS `OIDC_JWKS_URL`. Bearer JWT signature, issuer, audience and expiry are verified server-side with the reviewed RS256 allowlist. Unknown `kid` values force one JWKS refresh to support provider key rotation. Only provider-verified email claims are persisted; email is never an implicit account-link key. See `docs/runbooks/managed-oidc.md`.

## Verification freshness

Listings carry `verification_revision` and `approved_revision`. Publication and public discovery require an approval for the current revision. Material listing edits, property address/location/timezone edits and ready-media additions/deletions invalidate the previous approval and supersede stale pending verification cases.

## Secure media APIs

The metadata-only media registration endpoint is deprecated. Use:

- `POST /v1/me/listings/{listing_id}/media/uploads`
- `POST /v1/me/listings/{listing_id}/media/{media_id}/complete`
- `GET /v1/me/listings/{listing_id}/media`
- `DELETE /v1/me/listings/{listing_id}/media/{media_id}`
- `GET /v1/search/parking/{listing_id}/media`

Uploads target private quarantine storage. Completion creates durable PostgreSQL processing intent. Workers decode JPEG/PNG/WebP, enforce encoded and decoded limits, re-encode metadata-free WebP primary/thumbnail objects and mark only sanitized objects `ready`. Production uses private S3-compatible storage. See `docs/runbooks/media-processing.md`.

## Route-service discovery and freshness

Milestone 10 adds a typed route-service domain for `water`, `sanitation`, `mechanic`, `fuel` and `emergency` resources. A contributor submission is evidence and remains non-public until moderator/admin review.

Authenticated contribution/moderation endpoints:

- `POST /v1/me/route-services`
- `POST /v1/me/route-services/{service_id}/observations`
- `GET /v1/admin/route-services/review-queue`
- `POST /v1/admin/route-services/{service_id}/review`
- `GET /v1/admin/route-services/observation-review-queue`
- `POST /v1/admin/route-services/observations/{observation_id}/review`

Public discovery endpoints:

- `GET /v1/search/services/nearby`
- `GET /v1/search/services/{service_id}`

Nearby search uses PostGIS geography distance and deterministic distance/ID cursors. `fresh_only=true` is the default. An explicitly requested stale fallback remains labelled `stale` and exposes the prior verification timestamp rather than being treated as current.

Approved route-service records separate moderation, operating, seasonal, freshness and confidence state. Initial freshness windows are 14 days for water/sanitation, 30 days for mechanics and 7 days for fuel/emergency services. Confidence is an explainable `low`, `medium` or `high` value with a reason code derived from reviewed provenance.

Community `confirm_open`, closure, incorrect-data and could-not-verify observations are append-oriented and reporter-idempotent. They do not mutate authoritative service state before moderator/admin acceptance. Contributor/reporter identities and moderation internals are not part of public route-service responses.

## Payment configuration

Local configuration uses the deterministic fake provider. Razorpay Test Mode uses `PAYMENT_PROVIDER=razorpay` plus secrets from an untracked local environment or deployment secret store. NomadGrid never trusts client-supplied money: server pricing freezes an immutable booking-price snapshot and confirmation requires verified captured-provider evidence with matching order, amount and currency.

Signed provider webhooks enter through `POST /v1/payments/webhooks/{provider_name}`. Signatures are verified against raw request bytes before parsing and provider event IDs are deduplicated.

## Reviews, booking chat and notifications

Reviews are transaction-backed. Booking chat is private and participant-scoped, with message idempotency/read state and a PostgreSQL-backed message abuse limit. Private message bodies are not copied into audit/outbox/notification payloads.

PostgreSQL `outbox_events` is durable notification intent. Celery/Valkey coordinates projection/retry only. M9 uses the same worker application for notification cycles and durable media-processing cycles; media scheduling is a no-op under local process-only storage.

## Platform rate limiting

Valkey-backed request throttling applies separate public, authenticated read/write and financial classes. Authenticated limiter keys are derived from a SHA-256 digest of the Authorization value rather than storing the token. Anonymous client IP honors `X-Forwarded-For` only when the direct peer is inside configured trusted-proxy CIDRs. Valkey outage fails the limiter open with telemetry/logging; database/domain correctness does not depend on cache health.

## Observability

Set `OTEL_ENABLED=true` and a private `OTEL_EXPORTER_OTLP_ENDPOINT` to enable FastAPI/HTTPX/SQLAlchemy tracing. Sensitive credentials, private messages and exact host-location data must not be captured. See `docs/runbooks/observability.md`.

## Production validation

Production startup rejects development auth, fake payments, local object storage, incomplete/insecure OIDC configuration, wildcard CORS and incomplete reviewed payment configuration. Secrets must be supplied through deployment secret storage.

## Quality

Run `make backend-check` from the repository root. CI migrates PostgreSQL/PostGIS to head, executes all prior integration suites plus M10 route-service freshness/moderation tests, proves `0010 -> 0009 -> 0010`, regenerates OpenAPI/TypeScript artifacts with zero drift, and runs web, Playwright, Celery worker/beat and Docker smoke contracts. GitHub Actions and the CI `uv` installer are pinned; the repository contract rejects mutable remote Action references.
