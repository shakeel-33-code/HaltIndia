# NomadGrid API

The runtime entry point is `nomadgrid.app:app`; implementation code lives under `backend/src/nomadgrid` so domain modules remain independent of deployment packaging.

## Local development

Use the root quick-start and `docs/runbooks/local-development.md`. Local/test environments may use the development identity adapter and deterministic fake payment provider. They are blocked from acting as production credentials/providers.

```bash
cd backend
uv sync --frozen
uv run alembic upgrade head
uv run uvicorn nomadgrid.app:app --reload
```

## Milestone 7 payment configuration

Default local configuration:

```text
PAYMENT_PROVIDER=fake
FAKE_PAYMENT_SECRET=local-fake-payment-secret
```

Razorpay Test Mode can be exercised locally by setting `PAYMENT_PROVIDER=razorpay` and providing `RAZORPAY_KEY_ID`, `RAZORPAY_KEY_SECRET`, and `RAZORPAY_WEBHOOK_SECRET` through an untracked local environment or deployment secret store. Never commit provider credentials.

NomadGrid does not accept a client-supplied amount for provider order creation. Host listing pricing is stored server-side; payment preparation freezes an immutable booking-price snapshot. Checkout confirmation requires provider signature verification plus a provider-fetched captured payment with matching order, amount and currency.

Signed provider webhooks enter through:

```http
POST /v1/payments/webhooks/{provider_name}
```

Razorpay-style webhook signatures are verified against the raw request body before JSON parsing. Event IDs are deduplicated and only a SHA-256 payload hash plus normalized processing metadata is retained; raw provider payloads and signatures are not stored in financial tables.

Traveller payment endpoints include:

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

Payment-order and refund mutations require `X-Idempotency-Key`. All IDs, amounts, currencies and lifecycle transitions are still validated server-side; idempotency does not authorize a caller or make untrusted data authoritative.

## Quality

Run:

```bash
make backend-check
```

CI additionally starts PostgreSQL/PostGIS + Valkey, migrates an empty database to head, executes identity/supply/search/inventory/booking/payment integration suites, proves the full Milestone 7 downgrade to `0005` and re-upgrade, regenerates OpenAPI/TypeScript artifacts with zero drift, and runs the web and Docker smoke contracts.
