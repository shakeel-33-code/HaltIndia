# Database schema

PostgreSQL + PostGIS is NomadGrid's authoritative transactional, geospatial, allocation and financial store. Valkey is never authoritative for booking or money state.

## Schema revisions

- `0001`: PostGIS capability.
- `0002`: users, roles, profiles, vehicles and audit records.
- `0003`: properties, parking listings, listing media metadata and verification review.
- `0004`: property timezone, inventory units, recurring availability, exceptions and temporary holds.
- `0005`: shared `inventory_allocations` plus durable bookings.
- `0006`: listing pricing, immutable booking-price snapshots, payment orders/transactions, webhook events, refunds, financial ledger, and `confirmed` booking state.
- `0007`: Milestone 7 invariant hardening: one captured payment per payment order and database immutability for booking-price snapshots.

## Core marketplace tables

### `users`, `user_roles`, `profiles`, `vehicles`

Canonical managed-auth identity, multi-role authorization, profile data and owned vehicle dimensions. Registration storage remains privacy-minimized.

### `properties`, `parking_listings`, `listing_media`, `verification_cases`

Host-controlled supply. Properties own exact structured addresses and PostGIS geography. Parking listings contain typed physical constraints and independent lifecycle/verification state. Public search exposes only active-property, published, approved supply and does not return exact pre-booking address data. Listing media stores metadata only.

### `inventory_units`, `availability_rules`, `availability_exceptions`

Reservable capacity and host-local availability policy. Recurring windows are interpreted in the property's IANA timezone; allocation timestamps are absolute timezone-aware instants.

### `inventory_allocations`

Single occupancy layer for temporary holds and bookings. Each allocation has a generated half-open `tstzrange(starts_at, ends_at, '[)')`. A partial GiST exclusion constraint rejects overlapping active allocations for the same inventory unit. This is the database-authoritative double-allocation guard.

### `inventory_holds`

Short-lived traveller hold records linked one-to-one to an allocation. Holds are idempotent per traveller and transition through active/released/expired/converted state.

### `bookings`

Durable hold conversions linked one-to-one to the same allocation. Status is `pending_payment`, `confirmed`, `cancelled` or `expired`. Payment confirmation does not create a new allocation; it preserves the existing active occupancy. Cancellation, expiry or a fully processed refund releases the allocation.

## Milestone 7 pricing and financial tables

### `parking_listing_pricing`

Current host-controlled listing price using integer minor units. Billing unit is `flat`, `hour` or `day`; currency is an uppercase three-character code. This is source pricing, not immutable booking evidence.

### `booking_price_snapshots`

One server-generated price snapshot per booking containing listing, billing unit, unit price, billable units, subtotal and total. No amount used for provider order creation is accepted from the client. Milestone 7 hardening rejects UPDATE or DELETE at the database layer so an existing payable amount cannot be silently rewritten.

### `payment_orders`

One provider order per booking, with traveller ownership, provider identifier, provider order ID, amount/currency, normalized status and a traveller-scoped idempotency key. Provider IDs are unique within provider.

### `payment_transactions`

Normalized provider payment attempts. Captured/authorized/failed state is separate from booking state. A partial unique index permits at most one `captured` transaction per payment order even under concurrency.

### `payment_webhook_events`

Deduplication and processing metadata for signed provider events. Stores provider/event ID, event type, SHA-256 hash of the verified raw body, processing status and safe error code. Raw provider payloads and webhook secrets are not stored.

### `refunds`

Traveller-owned refund workflow linked to one captured payment transaction. Amounts are integer minor units and refund requests are user-scoped/idempotent. Total pending+processed refunds cannot be requested beyond the captured amount at the service/transaction boundary.

### `payment_ledger_entries`

Append-only evidence for captured payments and processed refunds. Entries reference booking/order/transaction/refund IDs, amount and currency. A database trigger rejects UPDATE and DELETE. Money entries are recorded as positive amounts with the financial effect represented by `entry_type`.

### `audit_records`

Append-oriented operational/security audit records. Payment audit metadata contains safe identifiers/state only, not credentials, signatures or raw payment payloads.

## Key integrity rules

- `(auth_issuer, auth_subject)` is unique.
- Vehicles, properties, listings, inventory, holds, bookings, payment orders and refunds are ownership-scoped.
- Public supply eligibility remains active property + published listing + approved verification.
- Active allocation overlap is rejected in PostgreSQL.
- One hold maps to at most one booking; one booking maps to one allocation.
- One booking has at most one payment order and one immutable price snapshot.
- Provider webhook event IDs are unique per provider.
- A payment order has at most one captured payment transaction.
- Captured payment order ID, amount and currency must match server-authoritative booking money before confirmation.
- Financial ledger entries and booking price snapshots are immutable at the database layer.
- NomadGrid stores no card number, CVV, UPI credential or payment-provider secret in application domain tables.
