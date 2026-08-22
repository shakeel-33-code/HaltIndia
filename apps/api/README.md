# NomadGrid API

The runtime entry point is `nomadgrid.app:app`; implementation code lives under `backend/src/nomadgrid` so domain modules remain independent of deployment packaging.

## Local development

Use the root quick-start and `docs/runbooks/local-development.md`. Local/test environments may use the development identity adapter and deterministic fake payment/notification providers. They are blocked from acting as production credentials/providers.

```bash
cd backend
uv sync --frozen
uv run alembic upgrade head
uv run uvicorn nomadgrid.app:app --reload
```

## Payment configuration

Default local configuration:

```text
PAYMENT_PROVIDER=fake
FAKE_PAYMENT_SECRET=local-fake-payment-secret
```

Razorpay Test Mode can be exercised locally by setting `PAYMENT_PROVIDER=razorpay` and providing `RAZORPAY_KEY_ID`, `RAZORPAY_KEY_SECRET`, and `RAZORPAY_WEBHOOK_SECRET` through an untracked local environment or deployment secret store. Never commit provider credentials.

NomadGrid does not accept a client-supplied amount for provider order creation. Host listing pricing is stored server-side; payment preparation freezes an immutable booking-price snapshot. Checkout confirmation requires provider signature verification plus a provider-fetched captured payment with matching order, amount and currency.

Signed provider webhooks enter through `POST /v1/payments/webhooks/{provider_name}`. Signatures are verified against raw request bytes before parsing. Event IDs are deduplicated and only normalized metadata plus a SHA-256 body hash is retained.

## Milestone 8 booking communication

Reviews are transaction-backed:

- `POST /v1/me/bookings/{booking_id}/review`
- `POST /v1/me/host/bookings/{booking_id}/review`
- `GET /v1/search/parking/{listing_id}/reviews`
- `GET /v1/me/reviews/received`
- `POST /v1/admin/reviews/{review_id}/hide`
- `POST /v1/admin/reviews/{review_id}/restore`

Traveller-to-listing and host-to-traveller reviews require a confirmed booking whose allocation has ended. Public listing review responses use a privacy-reduced author projection. Host-to-traveller reviews remain private to the reviewed traveller in M8.

Booking chat is private and booking-scoped:

- `GET /v1/me/booking-conversations`
- `GET /v1/me/booking-conversations/{booking_id}/messages`
- `POST /v1/me/booking-conversations/{booking_id}/messages`
- `POST /v1/me/booking-conversations/{booking_id}/read`

Participants are derived from the booking traveller and property owner. New messages require a confirmed booking. Message creation requires `X-Idempotency-Key`, is text-only up to 2,000 characters, and has a PostgreSQL-backed per-booking rate limit. Private message bodies are not copied to audit or outbox notification payloads.

## Notifications and workers

In-app notification endpoints:

- `GET /v1/me/notifications`
- `GET /v1/me/notifications/unread-count`
- `POST /v1/me/notifications/{notification_id}/read`
- `POST /v1/me/notifications/read-all`

PostgreSQL `outbox_events` is the durable source of notification intent. Celery and Valkey coordinate projection/retry only; the API does not depend on Valkey health. Local Docker starts `notification-worker` and `notification-beat`. See `docs/runbooks/notifications-worker.md`.

The worker currently uses a deterministic fake notification provider. Production email, SMS and push providers are intentionally deferred.

## Existing payment endpoints

Traveller payment endpoints:

- `POST /v1/me/bookings/{booking_id}/payment-order`
- `GET /v1/me/bookings/{booking_id}/payment-order`
- `POST /v1/me/payment-orders/{payment_order_id}/verify-checkout`
- `POST /v1/me/bookings/{booking_id}/refunds`
- `GET /v1/me/bookings/{booking_id}/refunds`

Host pricing endpoints:

- `GET /v1/me/listings/{listing_id}/pricing`
- `PUT /v1/me/listings/{listing_id}/pricing`

Admin reconciliation:

- `GET /v1/admin/payments/reconciliation/{booking_id}`

Payment-order and refund mutations require `X-Idempotency-Key`. All IDs, amounts, currencies and lifecycle transitions are validated server-side; idempotency does not authorize a caller or make untrusted data authoritative.

## Quality

Run `make backend-check` from the repository root. CI additionally starts PostgreSQL/PostGIS + Valkey, migrates an empty database to head, executes all prior integration suites plus M8 reviews/messaging/notification coverage, proves `0008 -> 0007 -> 0008`, regenerates OpenAPI/TypeScript artifacts with zero drift, and runs web, Playwright, Celery worker/beat and Docker smoke contracts.
