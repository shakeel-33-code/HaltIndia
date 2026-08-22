# NomadGrid AI build log

This file is the durable build history for meaningful AI-assisted engineering work. It records scope, decisions, checks, failures discovered during implementation, known limitations, and work deliberately deferred. Chat history is not a source of truth.

## 2026-08-22 — Milestone 0 repository foundation

Established `shakeel-33-code/HaltIndia` as the GitHub home of the NomadGrid product/code namespace. Added repository governance, ADR conventions, documentation structure, Docker local infrastructure, PostgreSQL/PostGIS, Valkey, CI, environment conventions, security baseline, runbooks, OSS inventory and third-party notices.

Key decisions: modular monolith first; PostgreSQL/PostGIS is authoritative transactional/geospatial state; Valkey is ephemeral coordination only; milestone work proceeds through branches and pull requests. PR #1 merged after the repository/infrastructure contract passed.

---

## 2026-08-22 — Milestone 1 backend/web skeleton

Added the runnable FastAPI/Next.js foundation, async SQLAlchemy, structured logging, request/correlation IDs, health/readiness, Alembic `0001`, deterministic OpenAPI export/generated TypeScript client, frozen Python/Node lockfiles, Vitest/Playwright, Docker API/web images and full-stack Compose smoke. Ruff, mypy, generated-contract, web and Docker gates became the baseline CI contract.

---

## 2026-08-22 — Milestone 2 identity, profiles and vehicles

Added the provider-neutral managed-auth boundary, canonical users keyed by `(auth_issuer, auth_subject)`, multi-role accounts, profiles/onboarding, owned vehicle dimensions, privacy-minimized registration metadata, audit records and Alembic `0002`. Production authentication remains fail-closed until a concrete managed OIDC adapter is configured.

---

## 2026-08-22 — Milestone 3 properties and typed parking listings

Added host-owned properties with exact PostGIS geography, typed parking listings with explicit physical constraints, listing lifecycle separate from verification state, moderator/admin review history, server-generated media storage keys and Alembic `0003`. Initial client-controlled media-key and submit/verification coupling issues were corrected before acceptance. Real object upload/security processing remained deferred.

---

## 2026-08-22 — Milestone 4 geo search and vehicle compatibility

Added public PostGIS nearby/bounding-box parking search, deterministic cursor pagination, published/approved filtering, privacy-reduced public location projection, and deterministic `compatible` / `incompatible` / conservative `unknown` vehicle-fit evaluation. A nullable PostgreSQL cursor predicate initially caused `AmbiguousParameter`; query construction was corrected instead of weakening validation.

---

## 2026-08-22 — Milestone 5 inventory, availability and temporary holds

Added inventory units, property-local recurring availability, explicit exceptions, ten-minute traveller holds, idempotency and Alembic `0004`. PostgreSQL `tstzrange` + partial GiST exclusion became the final arbiter of overlapping active holds. Expiry correctness does not depend on Celery or Valkey. CI includes a 50-way overlapping allocation race that must produce exactly one active hold. An Alembic exclusion-constraint downgrade issue was corrected and rollback/re-upgrade was proven.

---

## 2026-08-22 — Milestone 6 booking engine

Added Alembic `0005`, shared `inventory_allocations`, database trigger synchronization for existing hold APIs, durable bookings and hold-to-booking conversion that retains the same active allocation. Bookings start in `pending_payment`; cancellation/expiry releases the allocation. Booking creation is idempotent, traveller/host ownership is isolated, vehicle compatibility is re-evaluated, incompatible vehicles are blocked, and `unknown` fit requires explicit acknowledgement.

The central invariant is that one inventory unit/time period has at most one active allocation regardless of whether that allocation represents a temporary hold or booking. Payment confirmation was intentionally deferred so booking/allocation correctness could be proven independently of payment-provider behavior.

---

## 2026-08-22 — Milestone 7 pricing, payments, webhooks and refunds

### Approved scope

Server-authoritative listing pricing and booking price snapshots; provider-neutral payment boundary; Razorpay Test Mode adapter; deterministic fake provider; idempotent payment orders; checkout signature verification; signed raw-body webhooks with deduplication; captured-payment ledger; booking confirmation; refund foundation; reconciliation; migration/rollback coverage; generated client updates; M0 `.env` repository-contract fix. Payouts, commission policy, tax invoices, wallets, chargebacks and complete checkout UI remain outside this milestone.

### Implementation

- Added typed host listing pricing in integer minor units with `flat`, `hour` and `day` billing units.
- Added one immutable server-generated price snapshot per payable booking. Client-supplied money is never used to create a provider order.
- Added `PaymentProvider` protocol, deterministic local/test fake provider, and a Razorpay adapter implemented with the existing `httpx` dependency plus standard-library HMAC. No Razorpay SDK/runtime dependency was added.
- Added provider payment orders with traveller-scoped idempotency and one order per booking.
- Added checkout verification that requires a valid provider signature, provider-fetched `captured` state, and exact order/amount/currency match before booking confirmation.
- Added signed webhook verification against raw request bytes before JSON parsing. `(provider, event_id)` deduplicates retries; a repeated event ID with a different body hash is rejected.
- Added normalized payment transactions and database hardening so at most one captured payment exists per payment order.
- Added append-only `payment_ledger_entries` for captured payments and processed refunds. Database triggers reject ledger UPDATE/DELETE. Booking price snapshots are likewise database-immutable.
- Added refund requests with traveller/provider idempotency and protection against refunding more than the remaining captured amount. Partial processed refunds preserve a confirmed booking; a full processed refund cancels the booking and releases its allocation.
- Added admin-only payment reconciliation that compares provider order truth with local order/booking state.
- Preserved captured payment truth even when a booking can no longer be confirmed: financial evidence remains recorded and reconciliation surfaces the conflict rather than silently discarding provider truth.
- Added Alembic `0006` for pricing/payment/refund/ledger schema and `0007` for one-capture and immutable-price hardening. CI rolls the whole Milestone 7 schema back to `0005` and re-upgrades to head.
- Added pricing/payment-provider unit tests and payment integration coverage for idempotent payment orders, invalid checkout signature, captured confirmation, partial/full refund behavior, wrong-money webhook rejection, duplicate webhook no-op behavior and cross-user payment isolation.
- Fixed the Milestone 0 local `.env` contract bug: an untracked local `.env` is now allowed, while a Git-tracked `.env` remains rejected; a stdlib regression test protects this behavior.
- Regenerated OpenAPI and the TypeScript API client and kept ordinary CI read-only after temporary deterministic synchronization.

### Failures discovered and corrected

- Initial payment source needed automated Ruff formatting and later Ruff identified a remaining overlong captured-payment conflict message; the source was corrected rather than weakening the lint gate.
- Payment design review identified a second-capture edge case. A service guard plus partial unique database index now prevent two different captured payments for one provider order, including under concurrency.
- Payment design review also identified that a late captured payment must remain financial evidence even if booking confirmation conflicts with expired/cancelled local state. Capture ledger recording now precedes booking-state application and reconciliation exposes the mismatch.
- Documentation from Milestone 6 was stale in database/security/build-log files; Milestone 7 synchronizes the durable repository documentation instead of relying on chat history.

### Security and privacy posture

- NomadGrid stores no card number, CVV, UPI credential or provider API/webhook secret in domain tables.
- Fake payments are blocked outside non-production environments.
- Browser success callbacks alone never confirm bookings.
- Webhook signatures are verified before parsing; raw provider payloads and signatures are not persisted in audit metadata.
- PostgreSQL is authoritative for payment state and immutable financial evidence; Valkey is not a financial source of truth.

### Known limitations / intentionally deferred work

- Razorpay support is a test/sandbox foundation; no production credentials are committed or enabled by the milestone.
- Sophisticated cancellation/refund policy, automatic late-capture remediation, chargeback/dispute handling, payouts, settlement jobs, platform commission, GST/tax invoicing and payout KYC remain later work.
- The complete traveller checkout UI remains deferred.
- Production managed OIDC, real object-storage upload processing, route-provider integrations, notifications and messaging remain unimplemented.
- GitHub Actions major-version tags and branch-protection policy remain production hardening items before live launch.
