# Threat model baseline

## Assets

High-value assets include external-identity mappings, roles, profile data, vehicle dimensions/registration fragments, host addresses/exact coordinates, parking constraints, listing media metadata, verification decisions, inventory schedules, allocation/hold/booking state, booking-price snapshots, provider order/payment/refund identifiers, signed-webhook processing state, financial ledger entries, private booking messages, host-to-traveller reviews, notification/read state, outbox delivery state and audit records. Future assets include incident evidence, payout/KYC state and tax documents.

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
Pricing / payments
  | server-authoritative money + external provider boundary
Reviews / booking messaging
  | transaction-derived participants and private content
PostgreSQL transactional outbox
  | durable notification intent
Celery worker / beat
  | retryable processing
Valkey
  | ephemeral broker/coordination only
NotificationProvider
  | external delivery boundary (fake only in M8)
PostgreSQL
  | authoritative geo + allocation + booking + financial + communication + outbox state
Admin/trust operations
  | privileged review moderation/reconciliation + audit
```

## Implemented baseline controls

- Production identity fails closed until an approved managed-auth adapter is configured; development auth is non-production only.
- Ownership checks use authenticated NomadGrid user IDs and not-found semantics across ownership boundaries.
- Public search exposes only active-property, published, approved supply and omits exact pre-booking addresses.
- Vehicle compatibility is deterministic; unknown hard constraints remain `unknown`.
- Inventory/booking occupancy is enforced by PostgreSQL shared allocation ranges, not cache-only locks.
- Hold, booking, payment-order, refund and message retries are idempotent at their mutation boundaries.
- Booking confirmation retains the same active allocation created by the hold.
- Payment capture/refund evidence is validated and append-oriented/immutable where required.

## Milestone 8 threats

- A user guesses another booking ID and reads or posts private messages.
- A host or traveller messages outside a legitimate booking relationship.
- A cancelled/refunded booking continues accepting new messages.
- Message retry or concurrent submit creates duplicate content.
- Message spam overwhelms a host/traveller or notification pipeline.
- Private message text leaks into logs, audit metadata, outbox payloads or notification previews.
- An arbitrary user creates a public review without completing a transaction.
- A user creates repeated reviews for the same booking relationship or reviews the wrong target.
- Public review APIs expose auth/provider identifiers, email or other unnecessary identity data.
- Moderation rewrites historical review content rather than recording visibility action.
- A domain transaction commits but its notification intent is lost because the process crashes before broker publication.
- Valkey/Celery outage blocks booking/payment/review/message API transactions.
- Duplicate Celery tasks or concurrent workers create duplicate logical notifications.
- Provider retry loops run forever or provider failure becomes uninspectable.
- Notification IDs are enumerable across users and allow read-state mutation.
- Staff roles accidentally gain blanket access to private chat content without a separate incident-policy boundary.

## Milestone 8 mitigations

- Booking chat participants are derived from the existing booking traveller and property owner on every authorization decision. There is no client-controlled membership list.
- New messages require a `confirmed` booking. Historical conversation content remains readable to legitimate participants after cancellation/refund, but posting is rejected.
- Message body length is bounded to 2,000 characters, messages are plain text, and `(conversation_id, sender_user_id, idempotency_key)` prevents duplicate retries.
- A PostgreSQL-backed initial abuse limit caps a sender at 20 messages per booking per minute. This remains available even if Valkey is down.
- Message bodies are not copied into audit metadata, transactional outbox payloads or notification text. Notifications use generic event summaries and safe resource identifiers.
- Reviews require a confirmed booking whose allocation end time has passed. `(booking_id, target_type)` permits one traveller-to-listing and one host-to-traveller review relationship.
- Public listing reviews expose a privacy-reduced author display projection only. Host-to-traveller reviews remain visible to the reviewed traveller and are not public in M8.
- Moderator/admin review actions change only `visibility`/moderation metadata and append an audit record; author/rating/body/target are not edited by moderation APIs.
- Booking-confirmed/cancelled and refund-processed events are written by PostgreSQL triggers in the same transaction as domain state. Review/message services insert their outbox rows using the same SQLAlchemy transaction before commit.
- PostgreSQL is authoritative for pending outbox work, projected notifications and delivery attempts. Celery/Valkey is scheduling/coordination only. API services do not depend on Valkey health.
- Outbox uniqueness plus notification `outbox_event_id` uniqueness and `FOR UPDATE SKIP LOCKED` processing make duplicate worker execution converge on one logical notification.
- Delivery attempts have bounded automatic retries, persisted error codes and next-attempt timestamps. Exhausted failures remain inspectable rather than retrying indefinitely.
- Notification read mutations include authenticated `user_id` ownership predicates and return not-found across ownership boundaries.
- Moderator role does not automatically authorize private message content. Future abuse/incident access requires a separate reviewed trust boundary.

## Existing Milestone 7 payment controls

- Client-supplied money is never authoritative; provider order creation uses immutable server-generated booking price snapshots.
- Checkout verification requires provider signature verification plus provider-fetched captured state and exact order/amount/currency match.
- Webhooks are verified against raw request bodies, deduplicated by provider event ID/body hash, and cannot silently create duplicate capture effects.
- Payment ledger entries and booking-price snapshots reject UPDATE/DELETE at the database layer.
- Fake payments are blocked outside non-production environments; incomplete Razorpay production configuration fails closed.

## Known boundaries / later hardening

Milestone 8 is not a complete trust-and-safety or communications platform. Attachments, general direct messages, incident/report workflows, moderator private-chat evidence access, sophisticated anti-spam/risk scoring, public traveller reputation, review replies, production email/SMS/push providers and retention/deletion policy automation remain later work.

Milestone 7 commercial gaps also remain: sophisticated cancellation/refund policy, chargeback/dispute handling, payouts, settlement jobs, platform commission, GST/tax invoicing, payout KYC and production payment credentials. Production managed OIDC, safe object-upload processing, route-provider integrations, GitHub Actions pinning and branch-protection hardening also remain pre-launch work.

Each milestone must extend this model whenever it introduces new assets, entry points or external trust boundaries.
