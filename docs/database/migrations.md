# Database migrations

All application schema changes use Alembic from `backend/`.

```bash
cd backend
uv run alembic upgrade head
```

## Revisions

- `0001` enables PostGIS. Its downgrade deliberately does not drop the extension because PostGIS is an infrastructure capability and destructive extension removal is not a safe normal rollback.
- `0002` creates `users`, `user_roles`, `profiles`, `vehicles`, and `audit_records` plus their constraints and indexes.
- `0003` creates host-owned `properties`, typed `parking_listings`, `listing_media`, and `verification_cases`. It promotes the property location column to PostGIS `geography(Point,4326)` and creates a GiST spatial index.

Milestone 3 rollback is tested specifically to the prior application revision:

```bash
cd backend
uv run alembic downgrade 0002
uv run alembic upgrade head
```

This proves the new supply-domain migration can be removed and reapplied without altering Milestone 2 identity/profile/vehicle schema.

A production rollback must consider whether supply data has already been written. Downgrading `0003` drops properties, parking listings, media metadata and verification cases. Once real host data exists, use an explicit data-preservation/restore migration or restore plan rather than blindly executing the downgrade.
