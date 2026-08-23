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

---

## 2026-08-22 — Milestone 7 stabilization hotfix

Corrected payment integration test isolation after the M7 feature PR had been merged. Separate payment scenarios had reused the same traveller-scoped hold/booking idempotency keys, so persistence correctly returned an earlier resource to the later scenario. The hotfix made those setup keys scenario-specific rather than weakening idempotency or clearing the database between tests. Full repository, generated-contract, backend, database, web and Docker CI then passed, including the M7 rollback/re-upgrade proof. PR #9 merged as the clean M7 baseline.

---

## 2026-08-22 — Milestone 8 reviews, booking messaging and notifications

### Approved scope

Booking-backed traveller-to-listing and host-to-traveller reviews; moderator review visibility controls; private booking-scoped plain-text chat with participant authorization, idempotency, cursor pagination, read state and abuse throttling; PostgreSQL transactional outbox; durable in-app notifications; Celery worker/beat using Valkey only as broker coordination; deterministic fake notification provider; retry/backoff state; migration, generated-client, security/documentation and full regression coverage. General DMs, attachments, public traveller reputation, production email/SMS/push and full frontend screens remain deferred.

### Implementation

- Added Alembic `0008` with `reviews`, `booking_conversations`, `booking_messages`, `conversation_read_receipts`, `outbox_events`, `notifications` and `notification_deliveries`.
- Reviews require a confirmed booking whose allocation end time has passed. `(booking_id, target_type)` permits one traveller-to-listing and one host-to-traveller review. Public listing responses expose a privacy-reduced display name; host-to-traveller reviews remain private to the reviewed traveller. Moderator/admin hide/restore changes visibility and appends audit metadata without editing author/rating/body.
- Booking chat derives participants from the booking traveller and owning property host. There is one conversation per booking, text is limited to 2,000 characters, sender-scoped idempotency protects retries, `(created_at,id)` cursors provide deterministic message pagination, and read receipts drive unread counts.
- New messages require a confirmed booking. Historical content remains available to legitimate participants after cancellation, but new posting is blocked. A PostgreSQL-backed 20-message-per-minute per-booking/sender limit provides an initial abuse control independent of Valkey.
- `message.created` and `review.created` events are inserted in the same SQLAlchemy transaction as their originating records. Outbox payloads carry only safe identifiers; private message text is deliberately excluded.
- Booking `confirmed`/`cancelled` and refund `processed` lifecycle events are emitted by PostgreSQL triggers so the existing payment/booking implementation gains a transactional outbox guarantee without introducing a commit-then-publish gap.
- Added in-app notification list/unread/read APIs. `outbox_event_id` uniqueness makes projection idempotent.
- Added a provider-neutral notification delivery boundary and deterministic fake provider. Automatic provider retries persist status/attempts/next-attempt/error data and stop after a bounded attempt count so failures remain inspectable.
- Added Celery with Redis-protocol transport. Celery beat schedules notification cycles; workers consume against Valkey. Celery has no authoritative result backend. PostgreSQL remains the source of pending work, projected notifications and retry state, and the API does not depend on Valkey health.
- Added Docker worker/beat services and CI smoke coverage for worker connectivity.
- Regenerated OpenAPI/TypeScript contracts and added M8 review/messaging/notification integration coverage plus fake-provider retry unit coverage.
- Added ADR-0023, worker runbook, schema/migration/security/data-classification/domain-boundary/API/OSS/root documentation updates.

### Failures discovered and corrected during implementation

- The first deterministic sync stopped because Ruff reported SQL-line length and nested-context issues in the new migration, messaging, review, outbox and worker code. The source was reformatted/refactored rather than weakening Ruff.
- The temporary sync workflow was changed to commit deterministic formatting/lock/generated artifacts while still leaving normal CI responsible for strict lint/type/test acceptance. The temporary write workflow must be removed before final acceptance.
- M8 design review kept private message text out of outbox/notification/audit payloads and kept moderator private-message access out of scope rather than implicitly granting staff blanket conversation access.

### Security and privacy posture

- Booking IDs alone never grant message/review access; participant and ownership relationships are re-derived server-side.
- Message text is confidential and is not copied into notification summaries, outbox payloads or audit metadata.
- Public listing reviews do not expose email, auth subject or provider identity.
- PostgreSQL owns notification intent; Valkey/Celery outage delays delivery but does not invalidate committed domain state.
- Duplicate workers converge through database uniqueness plus row locking rather than producing duplicate logical in-app notifications.

### Known limitations / intentionally deferred work

- Production email, SMS and push providers are not configured; M8 supports in-app notifications plus a deterministic fake delivery adapter.
- Attachments, arbitrary direct messages, incident/report evidence access, sophisticated anti-spam/risk scoring, review replies and public traveller reputation remain deferred.
- Complete review/chat/notification frontend screens remain deferred to marketplace UI work.
- Production OIDC, object-upload security, route-provider integrations, payout/settlement/tax/dispute policy and live payment credentials remain later work.
- GitHub Actions immutable-SHA pinning and repository branch protection remain pre-launch hardening items.


---

## 2026-08-22 — Milestone 9 production trust foundation

Added standards-based OIDC/JWKS authentication, provider-verified email semantics, revision-bound parking verification, secure private-quarantine media processing with canonical WebP outputs, durable PostgreSQL media-processing intent, Valkey-backed platform rate limiting, OpenTelemetry/OTLP instrumentation, fail-closed production configuration validation and immutable GitHub Actions references. Material listing/property/media mutations invalidate stale approval; public search requires approval of the current revision. Production development adapters are blocked in production-like configuration.

Implementation validation corrected third-party typing boundaries, migration compatibility with historical constraints, generated-client synchronization and integration-test rate-limit coupling without weakening runtime safety rules. PR #11 merged as the M9 application baseline; PR #12 synchronized the durable threat-model and domain-boundary documentation.

---

## 2026-08-22 — Milestone 10 utilities, road services and freshness

Added typed traveller-service resources for water, sanitation, mechanics, fuel and emergency services on Alembic 0010. A shared PostGIS resource projection owns public service-point geodata, provenance, independent moderation/operational/seasonal state, deterministic verification expiry and explainable confidence. Category-specific one-to-one tables retain typed resource attributes instead of accepting arbitrary generic JSON.

Contributor submissions remain non-public until moderator/admin review. Community confirmations, closure reports, incorrect-data reports and could-not-verify reports are append-oriented, reporter-idempotent evidence and cannot mutate public truth before moderation. Public nearby discovery defaults to fresh resources, uses deterministic distance/ID pagination, and permits explicit stale fallback while retaining the stale label and prior verification timestamp.

Initial freshness policy is 14 days for water/sanitation, 30 days for mechanics and 7 days for fuel/emergency resources. PostgreSQL timestamps determine freshness at read time, so correctness does not depend on Celery or Valkey. M10 adds no third-party POI ingestion or runtime dependency; future provider datasets require separate licensing, attribution and provenance review.

Validation covers typed-detail enforcement, contribution/review authorization, pre-review invisibility, public privacy projection, fresh/stale behavior, observation idempotency, moderator refresh, PostGIS search and the 0010 to 0009 to 0010 migration proof alongside the full M0–M9 regression suite.


---

## 2026-08-22 — Milestone 11 inclusive stays

Added the inclusive-stay marketplace without creating a second reservation stack. A thin `bookable_resources` registry makes parking and stays share allocation, booking, payment, messaging, review and notification primitives while preserving resource-specific policy. Household, homestay, remote-host, hotel and lodge supply use explicit quality tiers, revision-bound verification, typed room/privacy/bed capacity, server-authoritative nightly pricing, request-to-book or instant booking, secure media processing and confirmed-booking-only residential arrival disclosure. Alembic `0011` carries the resource-neutralization and stay schema.


---

## 2026-08-23 — Milestone 12 community and safety intelligence

Implemented task-oriented community around local verification, route alerts, destination advice, meet-ups and safety reporting rather than a generic engagement feed. Added public/private route, destination, interest and trip communities; owner/moderator/member governance; bounded task-specific threads; user blocking; moderation reports; moderator-managed private membership; and verified-profile direct messaging separated from booking chat. Either-direction blocking prevents new messages, sender-scoped idempotency protects retries, and private message text is excluded from outbox, notification and audit payloads.

Added moderated PostGIS safety alerts with typed category/severity, explicit expiry, public nearby search, reporter-idempotent observations and moderator/admin review. User submissions remain non-public evidence until approved; expired alerts disappear from public search at read time. PostgreSQL/PostGIS remains authoritative and Valkey remains ephemeral coordination only. Alembic `0012` and the M12 integration suite enforce authorization, privacy, moderation, expiry and `0012 -> 0011 -> 0012` rollback invariants.


---

## 2026-08-23 — Milestone 13 travel programs and partner network

Added revision-bound operator verification and typed travel programs with explicit `lead`, `affiliate`, and `marketplace_booking` responsibility boundaries. Lead and affiliate flows never fabricate NomadGrid-owned booking or payment state; marketplace mode owns participant capacity, payment verification, refund handling and incident escalation. PostgreSQL/PostGIS remains authoritative for operator/program trust, departures, attribution and bookings. Alembic `0013` introduced the programs/partners domain, while `0014` normalized program-booking status to PostgreSQL text semantics while preserving its state CHECK constraint. PR #17 merged after repository, generated-contract, backend, database, web and Docker acceptance gates passed.


---

## 2026-08-23 — Milestone 14 route and journey intelligence

Introduced owner-scoped trips with provider-derived route snapshots, ordered waypoints, optional owned vehicles, route revision/expiry semantics and a replaceable routing-provider boundary. PostGIS route-corridor discovery composes existing parking, stay, route-service, safety-alert and travel-program truth without copying domain ownership. Parking results reuse deterministic vehicle compatibility, while route-service and safety projections retain freshness/confidence signals and all results expose explainable route-distance facts.

Added moderated route-correction evidence for closures, private roads, clearance, width, surface, seasonal access and vehicle restrictions. Reports remain non-authoritative until moderator/admin review. Added revision-bound offline trip-pack snapshots containing route/corridor data and safe booking identifiers while excluding private-message bodies and payment credentials. The deterministic fake routing provider is non-production only; production remains fail-closed until a reviewed routing adapter is configured. Alembic `0015` carries the journey schema and CI proves `0015 -> 0014 -> 0015`.


---

## 2026-08-23 — Milestone 15 pilot web app and corridor launch readiness

Converted the M0–M14 backend-heavy platform into a supervised corridor-pilot workflow. Added environment-driven pilot configuration that is disabled by default and fails closed in production unless a complete, valid corridor is configured. Added privacy-minimal constrained funnel events, authenticated concierge cases and moderator/admin stage-gate metrics without making pilot telemetry authoritative for marketplace, trust, routing, booking or payment state.

Added traveller onboarding, measured vehicle setup, route-corridor journey discovery, anchor parking supply onboarding through the existing host/property/listing verification flow, and a concierge operations console. Development identity headers are explicit opt-in for local pilot testing only; production remains governed by OIDC, non-fake routing/payments and private object-storage gates. Alembic `0016` carries pilot telemetry/case tables and CI proves `0016 -> 0015 -> 0016` alongside the full M0–M15 regression suite. A real launch corridor remains a field/business decision rather than a code default.


---

## 2026-08-23 — Milestone 16 live corridor pilot and production activation

Added versioned PostgreSQL-backed corridor activation with one-active-corridor enforcement, explicit acquisition cohorts, six reviewed production attestations, pause semantics and server-owned event attribution. Added evidence-based stage gates over verified published supply, corridor search success, confirmed/cancelled bookings and unresolved critical pilot cases. Stage-gate data remains derived evidence and cannot mutate authoritative marketplace state.

Added a real OSRM-compatible routing adapter behind the existing routing-provider boundary. Production now requires an HTTPS OSRM endpoint rather than merely rejecting the fake provider. OIDC, payment, private object-storage and routing production gates continue to fail closed. Alembic `0017` carries activation state and corridor attribution. A real geography, provider credentials, verified supply and named operations ownership remain deployment/field inputs rather than source-code defaults.


---

## 2026-08-23 — Milestone 17 real corridor operations and evidence gate

Added a controlled pilot cohort and append-only evidence gate on top of M16 production activation. Administrators explicitly invite users into a corridor cohort; travellers accept or withdraw through their own authenticated identity; completion is recorded only from active participation. Enrollment is operational evidence only and never grants listing, trust, booking or payment capability.

Operational pilot cases are now attributed server-side to the active corridor through a PostgreSQL insert trigger. Clients cannot choose corridor attribution. Alembic `0018` adds participant state, immutable evidence snapshots and immutable launch decisions.

Evidence snapshots materialize a bounded observation window from authoritative supply, corridor-search, booking, operational-case and cohort state. Each snapshot persists the exact thresholds used, blockers, expansion readiness and a SHA-256 digest of the normalized evidence payload. Historical snapshots cannot be edited or deleted.

Launch decisions reference one immutable snapshot. `expand` is rejected unless the selected snapshot passes every configured gate; `continue`, `pause` and `stop` remain explicit human decisions when evidence is incomplete or risk is unacceptable. The evidence layer never mutates booking, payment, listing, trust or routing truth.

Real geography selection, supplier acquisition, traveller recruitment, unit economics and field execution remain external pilot work. M17 records and gates the resulting evidence rather than fabricating it.

---

## 2026-08-23 — Milestone 18 commercial and financial hardening

Added versioned commercial policy revisions, immutable per-booking commercial snapshots, a balanced append-only marketplace subledger, supplier earnings, verified payout-destination references, deterministic settlement batches, manual-external payout instructions and confirmation, payment-dispute evidence, immutable invoice records and commercial metrics. Payment orders now use the server-owned commercial total; captured payments and processed refunds project into balanced financial journals without changing provider truth.

NomadGrid does not hard-code a five-percent commission or tax assumption. Global baseline policies preserve prior zero-fee behavior and administrators may approve explicit versioned corridor/category policies. The payout boundary is intentionally manual-external in M18: the system creates an instruction but never claims funds moved until an administrator records the reviewed external transfer reference. Alembic `0019` carries the schema and CI proves `0019 -> 0018 -> 0019`.
