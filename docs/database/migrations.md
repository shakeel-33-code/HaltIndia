# Database migrations

All application schema changes use Alembic from `backend/`.

```bash
cd backend
uv run alembic upgrade head
uv run alembic downgrade base
uv run alembic upgrade head
```

Milestone 1 revision `0001` enables PostGIS. Downgrade removes the Alembic revision state but deliberately does not `DROP EXTENSION postgis`; destructive removal of an infrastructure extension is not a safe normal rollback operation.
