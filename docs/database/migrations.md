# Database migrations

All application schema changes use Alembic from `backend/`.

```bash
cd backend
uv run alembic upgrade head
```

## Revisions

- `0001` enables PostGIS. Its downgrade intentionally does not drop the extension.
- `0002` creates identity, role, profile, vehicle and audit tables.
- `0003` creates host properties, typed parking listings, listing-media metadata and verification review; property location becomes PostGIS geography with a GiST index.
- `0004` adds property timezone metadata, inventory units, availability rules/exceptions and temporary holds with `btree_gist` plus a partial GiST exclusion constraint.
- `0005` replaces hold-only overlap enforcement with shared `inventory_allocations`, backfills existing holds, adds database trigger synchronization, and creates durable bookings. Hold-to-booking conversion keeps one active allocation.
- `0006` adds typed listing pricing, booking-price snapshots, payment orders, payment transactions, signed-webhook deduplication records, refunds, immutable financial ledger entries, and expands booking state to include `confirmed`.
- `0007` adds a partial unique index enforcing at most one captured payment transaction per payment order and makes booking-price snapshots database-immutable.
- `0008` adds booking-backed reviews, booking conversations/messages/read receipts, durable transactional outbox events, in-app notifications and notification delivery/retry state. Booking-confirmed/cancelled and refund-processed events are inserted by PostgreSQL triggers inside the same transaction that changes the domain row.

## Milestone 8 rollback proof

CI proves the M8 communication/notification schema can return to the stable M7 head and be recreated:

```bash
cd backend
uv run alembic downgrade 0007
uv run alembic upgrade head
```

The downgrade first removes booking/refund outbox triggers and functions, then notification/delivery/outbox records, read receipts, messages, conversations and reviews.

This is a development/test rollback proof. Once real reviews or private booking messages exist, a live downgrade from `0008` is destructive and is not an ordinary production rollback strategy. Disable affected endpoints/workers, preserve/export data as required, and prefer a forward-fix migration or controlled database restore.

The earlier M7 payment downgrade to `0005` is likewise destructive for live financial state and remains a test-only proof. PostGIS and `btree_gist` remain installed database capabilities across application downgrades rather than being destructively removed as part of routine rollback.
