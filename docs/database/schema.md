# Database schema

PostgreSQL + PostGIS is NomadGrid's authoritative transactional, geospatial, allocation, financial, communication and notification-intent store. Valkey is never authoritative for booking, money, review, message or notification intent.

## Schema revisions

- `0001`: PostGIS capability.
- `0002`: users, roles, profiles, vehicles and audit records.
- `0003`: properties, parking listings, listing media metadata and verification review.
- `0004`: property timezone, inventory units, recurring availability, exceptions and temporary holds.
- `0005`: shared `inventory_allocations` plus durable bookings.
- `0006`: listing pricing, immutable booking-price snapshots, payment orders/transactions, webhook events, refunds, financial ledger, and `confirmed` booking state.
- `0007`: payment invariant hardening: one captured payment per payment order and database immutability for booking-price snapshots.
- `0008`: booking-backed reviews, booking conversations/messages/read receipts, transactional outbox, in-app notifications and retryable delivery state.

## Core marketplace tables

### `users`, `user_roles`, `profiles`, `vehicles`

Canonical managed-auth identity, multi-role authorization, profile data and owned vehicle dimensions. Registration storage remains privacy-minimized.

### `properties`, `parking_listings`, `listing_media`, `verification_cases`

Host-controlled supply. Properties own exact structured addresses and PostGIS geography. Parking listings contain typed physical constraints and independent lifecycle/verification state. Public search exposes only active-property, published, approved supply and does not return exact pre-booking address data. Listing media stores metadata only.

### `inventory_units`, `availability_rules`, `availability_exceptions`

Reservable capacity and host-local availability policy. Recurring windows are interpreted in the property's IANA timezone; allocation timestamps are absolute timezone-aware instants.

### `inventory_allocations`

Single occupancy layer for temporary holds and bookings. Each allocation has a generated half-open `tstzrange(starts_at, ends_at, '[)')`. A partial GiST exclusion constraint rejects overlapping active allocations for the same inventory unit.

### `inventory_holds`, `bookings`

Holds are short-lived traveller records linked one-to-one to an allocation. Durable bookings retain that same allocation. Booking status is `pending_payment`, `confirmed`, `cancelled` or `expired`; cancellation, expiry or a fully processed refund releases the allocation.

## Pricing and financial tables

### `parking_listing_pricing`, `booking_price_snapshots`

Current host-controlled listing rates use integer minor units. One immutable server-generated snapshot freezes the payable booking amount. Snapshot UPDATE/DELETE is rejected at the database layer.

### `payment_orders`, `payment_transactions`, `payment_webhook_events`, `refunds`

Payment provider identifiers, normalized state, webhook deduplication and refund lifecycle. A payment order has at most one captured payment transaction. Webhook raw bodies/secrets are not stored.

### `payment_ledger_entries`

Append-only evidence for captured payments and processed refunds. A database trigger rejects UPDATE and DELETE.

## Milestone 8 communication and notification tables

### `reviews`

Booking-backed reputation event. `target_type` is either `listing` or `traveller`, with a constraint requiring exactly the corresponding target foreign key. Rating is 1–5; optional body is capped at 2,000 characters. `(booking_id, target_type)` is unique, enforcing one traveller-to-listing and one host-to-traveller review per booking relationship. Visibility is `visible` or `hidden`; moderation changes visibility rather than rewriting author/rating/body.

### `booking_conversations`

At most one conversation per booking. Participant membership is not duplicated in this table; authorization is derived from the booking traveller and owning property host.

### `booking_messages`

Private plain-text booking messages. Body length is 1–2,000 characters. `(conversation_id, sender_user_id, idempotency_key)` is unique so safe retries return one logical message. Chronological cursor queries use `(created_at, id)`.

### `conversation_read_receipts`

Per-conversation/per-user read marker with the most recently observed message ID and read timestamp. The participant relation is validated by the API against the booking rather than accepted from arbitrary caller input.

### `outbox_events`

Durable notification intent. Stores event/aggregate identifiers, recipient, privacy-safe JSON payload, processing state, attempts and retry timing. `(event_type, aggregate_id, recipient_user_id)` is unique. Booking-confirmed/cancelled and refund-processed rows are emitted by PostgreSQL triggers in the same transaction as the lifecycle state change; review/message services enqueue their events before the application transaction commits.

### `notifications`

Durable in-app notification projection with user ownership, kind, generic title/body, safe resource reference and read timestamp. `outbox_event_id` is unique, making projection idempotent even when workers race or retry.

### `notification_deliveries`

Provider-delivery attempt state for a projected notification: channel, status, attempts, due time, safe error code and sent timestamp. M8 uses a deterministic fake provider; external email/SMS/push providers are deferred. PostgreSQL owns retry state; Celery/Valkey only schedules processing.

### `audit_records`

Append-oriented operational/security audit records. Message content and provider credentials/signatures are not written into audit metadata.

## Key integrity rules

- `(auth_issuer, auth_subject)` is unique.
- Vehicles, properties, listings, inventory, holds, bookings, payment orders, refunds, conversations/messages and notifications are authorization-scoped.
- Public supply eligibility remains active property + published listing + approved verification.
- Active allocation overlap is rejected in PostgreSQL.
- One hold maps to at most one booking; one booking maps to one allocation.
- One booking has at most one payment order and one immutable price snapshot.
- Provider webhook event IDs are unique per provider; a payment order has at most one captured transaction.
- Financial ledger entries and booking price snapshots are immutable at the database layer.
- One review exists per booking/target relationship; review target shape and rating bounds are database-constrained.
- One booking has at most one conversation; message retry uniqueness is sender-scoped within that conversation.
- One logical outbox event exists per event/aggregate/recipient, and each outbox event projects to at most one in-app notification.
- Private message bodies are stored only in `booking_messages` and are not copied into outbox/notification payloads.
- NomadGrid stores no card number, CVV, UPI credential or payment-provider secret in application domain tables.
