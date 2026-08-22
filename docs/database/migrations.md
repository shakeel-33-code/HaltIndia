# Database migrations

All application schema changes use Alembic from `backend/`.

```bash
cd backend
uv run alembic upgrade head
```

## Revisions

- `0001` enables PostGIS. Its downgrade deliberately does not drop the extension because PostGIS is an infrastructure capability and destructive extension removal is not a safe normal rollback.
- `0002` creates `users`, `user_roles`, `profiles`, `vehicles`, and `audit_records` plus their constraints and indexes.

Milestone 2 rollback is tested specifically to the prior application revision:

```bash
cd backend
uv run alembic downgrade 0001
uv run alembic upgrade head
```

A production rollback must consider whether data has already been written to Milestone 2 tables. Dropping `0002` destroys those tables, so a deployed environment with real user data requires an explicit data-preservation/restore plan rather than blindly running the downgrade.
