# Local development runbook

## Prerequisites

- Python 3.13+
- Node.js 22.x
- pnpm 11.x
- Docker with Compose

## Setup

```bash
cp .env.example .env
make doctor
make infra-up
make infra-status
make check
```

`compose.yaml` starts PostgreSQL/PostGIS and Valkey only. There is no application server in Milestone 0.

## Reset local infrastructure

To stop without deleting data:

```bash
make infra-down
```

To deliberately delete the local database volume:

```bash
docker compose down -v
```

Never run the volume-deleting form against infrastructure containing data you intend to preserve.

## Troubleshooting

Use `docker compose ps` and `docker compose logs postgres valkey`. PostgreSQL 18 container storage uses `/var/lib/postgresql`; the compose volume intentionally follows that layout.
