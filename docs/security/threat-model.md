# Threat model baseline

## Assets

High-value assets include external-identity mappings, roles, profile data, vehicle dimensions/registration fragments, host addresses/exact coordinates, parking constraints, listing media metadata and sanitized objects, verification decisions/revisions, traveller route-service locations/provenance/freshness state, route-service observations and reporter identities, inventory schedules, allocation/hold/booking state, booking-price snapshots, provider order/payment/refund identifiers, signed-webhook processing state, financial ledger entries, private booking messages, host-to-traveller reviews, notification/read state, outbox delivery state and audit records. Future assets include incident evidence, payout/KYC state and tax documents.

NomadGrid does **not** store card numbers, CVV, UPI credentials, provider API secrets or webhook secrets in domain tables.

## Trust boundaries

```text
Managed OIDC identity provider
  | signed bearer-token identity assertion + JWKS
Internet clients
  | untrusted input
API authentication + ownership policy
  | application authorization
Supply/search/inventory/booking domains
  | marketplace state
Route-service contributors
  | untrusted utility/service claims and observations
Route-service moderation
  | reviewed public service projection + freshness evidence
Private object quarantine
  | untrusted image bytes
Media sanitizer worker
  | decoded/re-encoded trusted outputs
Pricing / payments
  | server-authoritative money + external provider boundary
Reviews / booking messaging
  | transaction-derived participants and private content
PostgreSQL transactional outbox/media jobs
  | durable async intent
Celery worker / beat
  | retryable processing
Valkey
  | ephemeral broker/rate-limit coordination only
NotificationProvider
  | external delivery boundary (fake only in current implementation)
PostgreSQL
  | authoritative geo + allocation + booking + financial + communication + verification + route-service + async-intent state
OpenTelemetry exporter
  | privacy-filtered operational telemetry
Admin/trust operations
  | privileged review moderation/reconciliation + audit
```

## Implemented baseline controls

- Production authentication uses standards-based OIDC/JWKS verification and fails closed on invalid issuer, audience, signature, algorithm, expiry or incomplete production configuration; development auth is non-production only.
- Email is treated as verified contact data only when the managed provider explicitly asserts `email_verified=true`; email equality never links accounts.
- Ownership checks use authenticated NomadGrid user IDs and not-found semantics across ownership boundaries.
- Public parking search exposes only active-property, published supply whose approved verification revision matches its current revision, and omits exact pre-booking addresses.
- Material listing/property/media changes invalidate stale approvals and supersede pending stale verification cases.
- Listing image bytes remain private in quarantine until bounded decode, actual-format validation, decompression protection, metadata stripping and canonical WebP re-encoding succeed.
- Public media APIs expose only sanitized `ready` objects; quarantine bytes are never public.
- Public route-service search exposes only moderated resources and defaults to non-expired freshness; stale fallback requires explicit request and remains labelled stale.
- Route-service contributor/report identities and internal moderation metadata are excluded from public route-service projections.
- Platform request throttling uses Valkey and fails open with structured telemetry if the cache is unavailable; PostgreSQL transactional invariants remain independent of Valkey health.
- OpenTelemetry is opt-in and must not capture authorization tokens, JWTs, payment/webhook signatures, private message bodies, exact host addresses or provider/storage credentials.
- GitHub Actions are pinned to immutable commit SHAs and the repository contract rejects future mutable remote Action references.
- Vehicle compatibility is deterministic; unknown hard constraints remain `unknown`.
- Inventory/booking occupancy is enforced by PostgreSQL shared allocation ranges, not cache-only locks.
- Hold, booking, payment-order, refund, message and route-service observation retries are idempotent at their mutation boundaries.
- Booking confirmation retains the same active allocation created by the hold.
- Payment capture/refund evidence is validated and append-oriented/immutable where required.

## Milestone 8 threats and mitigations

- Booking chat participants are derived from the existing booking traveller and property owner on every authorization decision. There is no client-controlled membership list.
- New messages require a `confirmed` booking. Historical conversation content remains readable to legitimate participants after cancellation/refund, but posting is rejected.
- Message body length is bounded to 2,000 characters, messages are plain text, and `(conversation_id, sender_user_id, idempotency_key)` prevents duplicate retries.
- A PostgreSQL-backed initial abuse limit caps a sender at 20 messages per booking per minute. This remains available even if Valkey is down.
- Message bodies are not copied into audit metadata, transactional outbox payloads or notification text. Notifications use generic event summaries and safe resource identifiers.
- Reviews require a confirmed booking whose allocation end time has passed. `(booking_id, target_type)` permits one traveller-to-listing and one host-to-traveller review relationship.
- Public listing reviews expose a privacy-reduced author display projection only. Host-to-traveller reviews remain visible to the reviewed traveller and are not public.
- Moderator/admin review actions change only visibility/moderation metadata and append an audit record; author/rating/body/target are not edited by moderation APIs.
- PostgreSQL is authoritative for pending outbox work, projected notifications and delivery attempts. Celery/Valkey is scheduling/coordination only. API services do not depend on Valkey health.
- Outbox uniqueness plus notification `outbox_event_id` uniqueness and `FOR UPDATE SKIP LOCKED` processing make duplicate worker execution converge on one logical notification.
- Delivery attempts have bounded automatic retries, persisted error codes and next-attempt timestamps. Exhausted failures remain inspectable rather than retrying indefinitely.
- Notification read mutations include authenticated `user_id` ownership predicates and return not-found across ownership boundaries.
- Moderator role does not automatically authorize private message content. Future abuse/incident access requires a separate reviewed trust boundary.

## Milestone 9 threats and mitigations

- JWT verification rejects invalid signatures, issuers, audiences, unsupported algorithms and expired/not-yet-valid tokens; JWKS keys are cached only for a bounded period so key rotation is supported.
- Production startup rejects development auth, fake payments, local object storage, wildcard CORS, insecure/missing OIDC configuration and incomplete reviewed provider configuration.
- Listing approvals are revision-bound. Material supply mutations increment `verification_revision`; publication and public search require `approved_revision = verification_revision`.
- Pending verification cases record the listing revision they represent and stale cases are superseded rather than silently approved.
- Media uploads use server-generated keys and short-lived authorization. Declared MIME type is not trusted as proof of actual image format.
- Media processing rejects corrupt/unsupported/oversized/decompression-bomb inputs and re-encodes outputs, removing embedded metadata before public delivery.
- Durable PostgreSQL media-processing jobs preserve retry intent if Celery/Valkey is unavailable.
- Rate-limit subjects use hashed bearer-token material or validated client IPs; bearer tokens themselves are not persisted in Valkey/logs.
- `X-Forwarded-For` is trusted only when the direct peer belongs to configured trusted-proxy networks.
- Telemetry excludes sensitive request content and secrets; tracing is optional and can be disabled without affecting application correctness.
- CI workflow dependencies are immutable by SHA and `uv` is version-pinned so validation does not silently change underneath a PR.

## Milestone 10 threats and mitigations

- A contributor can claim a nonexistent or unsafe water/fuel/emergency service. Contributions remain `pending` and are excluded from public search until moderator/admin approval.
- Approval is not treated as perpetual truth. Each approved service records `last_verified_at` and a category-specific `freshness_expires_at`; fresh-only search uses the timestamp directly at query time.
- Expired resources cannot silently appear as fresh. Stale fallback is opt-in and the response carries `freshness_state=stale` plus prior verification time.
- Moderation state, operational state, seasonality, freshness and confidence are distinct so a historically approved but temporarily closed/uncertain resource is not misrepresented as open/current.
- Community observations are append-oriented evidence. A submitted `confirm_open`, closure, incorrect-data or could-not-verify report does not mutate authoritative public state until moderator/admin acceptance.
- Observation retries are unique per reporter/idempotency key, preventing duplicate evidence from network retries.
- Accepted `report_incorrect`/`could_not_verify` observations lower confidence and immediately expire freshness instead of inventing replacement truth.
- Contributor and reporter user IDs, observation idempotency keys, reviewer IDs and internal moderation notes are not exposed through public service responses.
- Public route-service coordinates are intentionally navigable POI coordinates and are governed separately from private pre-booking host-property location privacy.
- Typed detail tables and category validation prevent a generic arbitrary JSON payload from bypassing category-specific constraints.
- M10 does not ingest third-party POI datasets. Future provider/import work requires explicit licensing, attribution, provenance and trust-boundary review before data becomes authoritative.
- Initial confidence is an explainable enum/reason derived from reviewed provenance. M10 does not use an opaque risk/ML score or unimplemented contributor reputation weighting.

## Existing Milestone 7 payment controls

- Client-supplied money is never authoritative; provider order creation uses immutable server-generated booking price snapshots.
- Checkout verification requires provider signature verification plus provider-fetched captured state and exact order/amount/currency match.
- Webhooks are verified against raw request bodies, deduplicated by provider event ID/body hash, and cannot silently create duplicate capture effects.
- Payment ledger entries and booking-price snapshots reject UPDATE/DELETE at the database layer.
- Fake payments are blocked outside non-production environments; incomplete Razorpay production configuration fails closed.

## Known boundaries / later hardening

The platform is not yet a complete trust-and-safety or production-operations system. Attachments, general direct messages, incident/report workflows, moderator private-chat evidence access, sophisticated fraud/risk scoring, public traveller reputation, review replies, production email/SMS/push providers, KYC, branch-protection administration and retention/deletion policy automation remain later work.

Commercial gaps also remain: sophisticated cancellation/refund policy, chargeback/dispute handling, payouts, settlement jobs, platform commission, GST/tax invoicing, payout KYC and production payment credentials. Route-provider integrations, route-corridor discovery, offline trip packs, third-party POI ingestion and cloud/IaC deployment also remain later milestones.

Each milestone must extend this model whenever it introduces new assets, entry points or external trust boundaries.
