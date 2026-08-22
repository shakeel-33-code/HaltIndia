# Database schema

PostgreSQL + PostGIS is NomadGrid's authoritative transactional, geospatial, allocation, financial, communication, notification-intent and trust-state store. Valkey is never authoritative for booking, money, review, message, verification, route-service freshness or media-processing intent.

## Schema revisions

- `0001`: PostGIS capability.
- `0002`: users, roles, profiles, vehicles and audit records.
- `0003`: properties, parking listings, listing media metadata and verification review.
- `0004`: property timezone, inventory units, recurring availability, exceptions and temporary holds.
- `0005`: shared `inventory_allocations` plus durable bookings.
- `0006`: listing pricing, immutable booking-price snapshots, payment orders/transactions, webhook events, refunds, financial ledger, and `confirmed` booking state.
- `0007`: payment invariant hardening: one captured payment per payment order and database immutability for booking-price snapshots.
- `0008`: booking-backed reviews, booking conversations/messages/read receipts, transactional outbox, in-app notifications and retryable delivery state.
- `0009`: verified-email state, listing verification revisions, secure media processing metadata/jobs and verification invalidation support.
- `0010`: typed route-service POIs, PostGIS service discovery, provenance/freshness/confidence state and moderated service observations.

## Core marketplace tables

### `users`, `user_roles`, `profiles`, `vehicles`

Canonical managed-auth identity, multi-role authorization, profile data and owned vehicle dimensions. `(auth_issuer, auth_subject)` remains the identity key. `email_verified` records whether the managed provider explicitly verified the persisted email; email is not an account-link key.

### `properties`, `parking_listings`, `verification_cases`

Properties own exact structured addresses/PostGIS geography. Parking listings contain typed physical constraints and independent lifecycle/verification state. M9 adds `verification_revision` and `approved_revision`: public/publishable supply requires an approval for the current revision. Material listing, property-location/address/timezone, and ready-media changes increment the revision and supersede pending review cases. Each verification case records the listing revision reviewed.

### `listing_media`, `media_processing_jobs`

Listing media begins in private quarantine. Metadata records quarantine/sanitized/thumbnail keys, sanitized hash/dimensions, expiry/processing timestamps, bounded processing attempts and safe error codes. `media_processing_jobs` is durable PostgreSQL intent for asynchronous decode/sanitize work. Only `ready` sanitized media may be exposed publicly; Celery/Valkey is coordination only.

### `inventory_units`, `availability_rules`, `availability_exceptions`

Reservable capacity and host-local availability policy. Recurring windows are interpreted in the property's IANA timezone; allocation timestamps are absolute timezone-aware instants.

### `inventory_allocations`

Single occupancy layer for temporary holds and bookings. Each allocation has a generated half-open `tstzrange(starts_at, ends_at, '[)')`. A partial GiST exclusion constraint rejects overlapping active allocations for the same inventory unit.

### `inventory_holds`, `bookings`

Holds are short-lived traveller records linked one-to-one to an allocation. Durable bookings retain that same allocation. Booking status is `pending_payment`, `confirmed`, `cancelled` or `expired`; cancellation, expiry or a fully processed refund releases the allocation.

## Route-service tables

### `route_services`

Shared authoritative projection for traveller utilities and road services. Categories are `water`, `sanitation`, `mechanic`, `fuel` and `emergency`.

Each row owns a public PostGIS `geography(Point,4326)` service location plus city/region/country projection. It independently records:

- moderation state: `pending`, `approved`, `rejected`;
- operational state: `open`, `temporarily_closed`, `could_not_verify`, `retired`;
- seasonality: `year_round`, `seasonal`, `unknown`;
- provenance: source type/reference and verification method;
- `last_verified_at` and deterministic `freshness_expires_at`;
- explainable `low`, `medium` or `high` confidence plus a reason code.

Approved records must have a verification timestamp. Freshness expiry, when present, must be later than the verification timestamp. A GiST location index supports nearby discovery.

### `water_service_details`

One-to-one typed water-resource attributes: potable status, refill method and vehicle accessibility.

### `sanitation_service_details`

One-to-one typed sanitation attributes: toilet/shower availability and waste/grey-water/black-water disposal capabilities.

### `road_service_details`

One-to-one details for mechanic/fuel/emergency categories: service kind, 24-hour state, roadside assistance, fuel types and emergency-service type.

### `route_service_observations`

Append-oriented community evidence linked to an approved route service. Observation types are `confirm_open`, `report_closed`, `report_incorrect` and `could_not_verify`. Submissions begin `pending`; moderator/admin review marks them `accepted` or `rejected`.

`(reporter_user_id, idempotency_key)` prevents duplicate retry rows. Reporter/reviewer identities remain internal and are not part of the public service projection.

An accepted observation may refresh or lower the authoritative service freshness/operational projection. A raw observation never directly becomes public truth before moderation.

## Pricing and financial tables

### `parking_listing_pricing`, `booking_price_snapshots`

Current host-controlled listing rates use integer minor units. One immutable server-generated snapshot freezes the payable booking amount. Snapshot UPDATE/DELETE is rejected at the database layer.

### `payment_orders`, `payment_transactions`, `payment_webhook_events`, `refunds`

Payment provider identifiers, normalized state, webhook deduplication and refund lifecycle. A payment order has at most one captured payment transaction. Webhook raw bodies/secrets are not stored.

### `payment_ledger_entries`

Append-only evidence for captured payments and processed refunds. A database trigger rejects UPDATE and DELETE.

## Communication and notification tables

### `reviews`

Booking-backed reputation event. Rating is 1–5, one review exists per booking/target relationship, and moderation changes visibility rather than rewriting author/rating/body.

### `booking_conversations`, `booking_messages`, `conversation_read_receipts`

Private booking-scoped text communication. Participant membership is derived from the booking rather than duplicated. Message retry uniqueness is sender-scoped; read markers drive unread state.

### `outbox_events`, `notifications`, `notification_deliveries`

Durable notification intent, user-owned in-app projection and retryable provider delivery state. PostgreSQL owns pending work and retry state; Celery/Valkey schedules processing.

### `audit_records`

Append-oriented operational/security audit records. Private message content and provider credentials/signatures are excluded from audit metadata.

## Key integrity rules

- `(auth_issuer, auth_subject)` is unique; email equality never links accounts.
- Only explicitly provider-verified OIDC email is persisted as verified contact data.
- Public parking supply requires active property + published listing + approved current verification revision.
- Pending parking verification cases are revision-specific; stale cases are superseded.
- Public listing media is sanitized `ready` media only; quarantine bytes are never public.
- Route-service contribution is not public until moderation approval.
- Route-service freshness is timestamp-derived at read time and does not depend on a worker.
- Stale route services cannot be returned by default fresh-only discovery.
- Community route-service observations cannot mutate public truth before moderator/admin acceptance.
- Route-service observation retry uniqueness is reporter scoped.
- Active allocation overlap is rejected in PostgreSQL.
- One hold maps to at most one booking; one booking maps to one allocation.
- One booking has at most one payment order and one immutable price snapshot.
- Provider webhook event IDs are unique per provider; a payment order has at most one captured transaction.
- Financial ledger entries and booking price snapshots are immutable at the database layer.
- One review exists per booking/target relationship.
- One booking has at most one conversation; message retry uniqueness is sender-scoped.
- One logical outbox event exists per event/aggregate/recipient, and each outbox event projects to at most one in-app notification.
- Private message bodies are stored only in `booking_messages` and are not copied into outbox/notification payloads.
- NomadGrid stores no card number, CVV, UPI credential or payment-provider secret in application domain tables.
