# Database migrations

All application schema changes use Alembic from `backend/`.

```bash
cd backend
uv run alembic upgrade head
```

## Revisions

- `0001` enables PostGIS. Its downgrade deliberately does not drop the extension because PostGIS is an infrastructure capability and destructive extension removal is not a safe normal rollback.
- `0002` creates `users`, `user_roles`, `profiles`, `vehicles`, and `audit_records` plus their constraints and indexes.
- `0003` creates host-owned `properties`, typed `parking_listings`, `listing_media`, and `verification_cases`. It promotes property location to PostGIS `geography(Point,4326)` and creates a GiST spatial index.
- `0004` adds property IANA timezone metadata and creates `inventory_units`, `availability_rules`, `availability_exceptions`, and `inventory_holds`. It enables `btree_gist`, generates half-open `tstzrange` allocation periods, and adds the partial GiST exclusion constraint that rejects overlapping active holds for one inventory unit.

Milestone 5 rollback is tested specifically to the prior application revision:

```bash
cd backend
uv run alembic downgrade 0003
uv run alembic upgrade head
```

The downgrade removes Milestone 5 inventory/availability/hold tables and the property timezone column, then the upgrade proves the schema can be recreated. The `btree_gist` extension is intentionally left installed as a database capability rather than destructively dropped during a normal application rollback.

A production rollback must consider persisted data. Downgrading `0004` destroys availability schedules and holds. Once real marketplace data exists, prefer a forward-fix or explicit data-preservation/restore migration rather than blindly running the destructive downgrade. The same principle applies to earlier domain revisions.
