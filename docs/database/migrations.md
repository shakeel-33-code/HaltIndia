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
- `0005` replaces hold-only overlap enforcement with shared `inventory_allocations`, backfills existing holds, adds database trigger synchronization, and creates durable bookings.
- `0006` adds typed listing pricing, booking-price snapshots, payment orders/transactions, signed-webhook deduplication records, refunds, immutable financial ledger entries, and `confirmed` booking state.
- `0007` enforces at most one captured payment transaction per payment order and makes booking-price snapshots database-immutable.
- `0008` adds booking-backed reviews, booking conversations/messages/read receipts, transactional outbox events, in-app notifications and notification delivery/retry state.
- `0009` adds verified-email state, listing verification/approved revisions, revision-specific verification cases, secure media quarantine/sanitized metadata, durable media-processing jobs and the database verification-invalidation function.
- `0010` adds typed route-service POIs for water, sanitation, mechanic, fuel and emergency resources, PostGIS location search, independent moderation/operational/seasonal state, provenance and freshness/confidence fields, category-specific detail tables and append-only moderated service observations.

## Milestone 10 rollback proof

CI proves M10 can return to the stable M9 head and be recreated:

```bash
cd backend
uv run alembic downgrade 0009
uv run alembic upgrade head
```

The `0010` downgrade removes route-service observations, typed detail tables and the route-service core table. It does not modify M0–M9 identity, booking, payment, communication, verification or media state.

This is a development/test rollback proof. Once real traveller-contributed service/provenance history exists, downgrading `0010` destroys that information. Disable the M10 APIs, preserve/export the route-service data, and prefer a forward-fix migration or controlled restore in production.

## Milestone 9 rollback proof

CI proves M9 can return to the stable M8 head and be recreated:

```bash
cd backend
uv run alembic downgrade 0008
uv run alembic upgrade head
```

Downgrade removes the verification-invalidation function and media-processing jobs, maps M9-only in-flight/deleted media states back to the prior archived state where necessary, removes new media metadata/revision columns, restores the M8 verification/media constraints, and removes `users.email_verified`.

Existing approved listings are migrated to `verification_revision=1` and `approved_revision=1`; the migration itself therefore does not silently revoke all prior approvals.

This remains a development/test rollback proof. Once M9 has processed real image objects or advanced verification revisions, a live downgrade is destructive to trust/history metadata. Stop affected workers/endpoints, preserve database/object-storage state, and prefer a forward-fix migration or controlled restore.

Earlier M7/M8 downgrades remain similarly test-only once real financial, review or private-message data exists. PostGIS and `btree_gist` remain installed database capabilities across application downgrades.
