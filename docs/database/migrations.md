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

## Milestone 7 rollback proof

CI proves that the complete Milestone 7 schema can return to the pre-payment application revision and be recreated:

```bash
cd backend
uv run alembic downgrade 0005
uv run alembic upgrade head
```

This test is appropriate for development/test databases. Downgrading from `0007`/`0006` destroys pricing, provider-order, transaction, webhook, refund and ledger records and maps any `confirmed` booking back into the pre-payment schema. Once real financial data exists, a production rollback must use an explicit preservation/restore procedure or, preferably, a forward-fix migration. Blind destructive downgrade is not an acceptable live-payment rollback strategy.

PostGIS and `btree_gist` remain installed database capabilities across application downgrades rather than being destructively removed as part of routine rollback.
