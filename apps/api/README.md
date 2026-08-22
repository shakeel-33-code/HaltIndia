# NomadGrid API

The runtime entry point is `nomadgrid.app:app`; implementation code lives under `backend/src/nomadgrid` so domain modules remain independent of deployment packaging.

## Local

```bash
cd backend
uv sync
uv run alembic upgrade head
uv run uvicorn nomadgrid.app:app --reload
```

Operational endpoints: `/health/live`, `/health/ready`. Public versioned API begins at `/v1`.
