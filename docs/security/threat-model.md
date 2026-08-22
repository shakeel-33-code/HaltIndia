# Threat model baseline

## Assets

High-value assets include external-identity mappings, roles, profile data, vehicle dimensions/registration fragments, host addresses/exact coordinates, parking constraints, listing media metadata, verification decisions, inventory schedules, allocation/hold/booking state, booking-price snapshots, provider order/payment/refund identifiers, signed-webhook processing state, financial ledger entries and audit records. Future assets include private messages, incident evidence, payout/KYC state and tax documents.

NomadGrid does **not** store card numbers, CVV, UPI credentials, provider API secrets or webhook secrets in domain tables.

## Trust boundaries

```text
Managed identity provider
  | authenticated identity assertion
Internet clients
  | untrusted input
API authentication + ownership policy
  | application authorization
Supply/search/inventory/booking domains
  | marketplace state
Pricing
  | server-authoritative money calculation
PaymentProvider adapter
  | external processor request/response
Signed webhook boundary
  | raw bytes + provider signature + event ID
PostgreSQL
  | authoritative geo + allocation + booking + financial state
Valkey
  | ephemeral coordination only
Admin/trust operations
  | privileged reconciliation/review actions + audit
```

## Implemented baseline controls

- Production identity fails closed until an approved managed-auth adapter is configured; development auth is non-production only.
- Ownership checks use authenticated NomadGrid user IDs and not-found semantics across ownership boundaries.
- Public search exposes only active-property, published, approved supply and omits exact pre-booking addresses.
- Vehicle compatibility is deterministic; unknown hard constraints remain `unknown`.
- Inventory/booking occupancy is enforced by PostgreSQL shared allocation ranges, not cache-only locks.
- Hold and booking retries are idempotent.
- Booking confirmation retains the same active allocation created by the hold.

## Milestone 7 payment threats

- A client supplies or tampers with the payable amount.
- A browser success callback is treated as proof of payment.
- A forged webhook confirms a booking.
- A valid webhook is replayed many times and creates duplicate financial effects.
- The same event ID is reused with a different body.
- Out-of-order provider events regress captured financial state.
- Two different captured payments are accepted for one payment order.
- A captured payment has the wrong order, amount or currency.
- Payment succeeds after the local booking has already expired/cancelled.
- Retry storms create duplicate provider orders or refunds.
- Refund totals exceed the captured payment.
- Cross-user reads/refunds expose or mutate another traveller's financial state.
- Provider secrets/signatures/raw payloads leak through logs or audit metadata.
- Provider/local state diverges and remains unnoticed.
- A developer or application mutation rewrites historical booking price or ledger evidence.

## Milestone 7 mitigations

- Host pricing is stored server-side in integer minor units. Provider order creation uses an immutable server-generated booking price snapshot; the client never supplies the amount used for provider order creation.
- Checkout verification requires a server-side provider signature check and a provider-fetched `captured` payment before confirmation.
- Webhooks are verified against the **raw request body** before JSON parsing. Invalid signatures are rejected before financial processing.
- `(provider, event_id)` is unique and the verified body SHA-256 is retained. Same-ID/same-body retries become no-ops; same-ID/different-body collisions are rejected.
- Payment order, provider payment ID, amount and currency must match before a capture can affect booking state.
- A partial unique database index allows at most one captured payment transaction per payment order even under concurrency.
- Captured provider truth is recorded in the payment transaction and immutable ledger even if the booking can no longer be confirmed; reconciliation then exposes the booking/payment conflict for remediation/refund rather than pretending the payment never happened.
- Payment ledger entries and booking-price snapshots reject UPDATE/DELETE at the database layer.
- Payment-order and refund creation require user-scoped idempotency; the provider refund adapter also forwards provider idempotency.
- Refund requests are constrained to the authenticated traveller's confirmed/captured booking and cannot exceed the remaining captured amount.
- Partial refund keeps the booking confirmed; full processed refund cancels the booking and releases its allocation.
- Payment provider credentials live in configuration/secret storage only. Audit metadata records safe state/currency identifiers, never credentials, webhook signatures or raw provider payloads.
- Admin-only reconciliation compares provider order state against local order/booking state and reports mismatches explicitly.
- Fake payments are blocked outside non-production environments. Razorpay configuration that is missing required credentials remains fail-closed.

## Known boundaries / later hardening

Milestone 7 is a payment/refund foundation, not a complete commercial policy. Sophisticated cancellation windows, chargeback/dispute handling, host payouts, platform commission, GST/tax invoicing, payout KYC, anti-fraud models, settlement reconciliation jobs, production payment credentials, production managed OIDC, safe object-upload processing and incident tooling remain later work.

Each milestone must extend this model whenever it introduces new assets, entry points or external trust boundaries.
