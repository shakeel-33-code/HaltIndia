# NomadGrid

NomadGrid is a location- and route-aware marketplace operating system for road travellers. The product is developed in the `shakeel-33-code/HaltIndia` repository while the product and code namespace remain **NomadGrid**.

## Milestone status

This repository is currently at **Milestone 0: repository governance and reproducible development environment**. Product features are intentionally not implemented yet.

## Architecture

NomadGrid starts as a **modular monolith with service-ready boundaries**. PostgreSQL + PostGIS is the authoritative transactional and geospatial store. Valkey is used only for ephemeral coordination such as caching, rate limiting, short-lived locks, and queue/broker duties. External providers are isolated behind application-owned interfaces.

```text
Web / Mobile / Admin
        |
      REST /v1
        |
FastAPI modular monolith
        |
PostgreSQL + PostGIS  <-- source of truth
        |
Transactional outbox --> Celery workers
        |
Provider adapters

Valkey: cache / coordination / broker only
```

## Toolchain baseline

- Python 3.13.15
- Node.js 22.23.2
- pnpm 11.9.0
- PostgreSQL 18 + PostGIS 3.6 local image
- Valkey 9.1.1 local image
- Docker Compose for local infrastructure

Application frameworks and their exact lockfile versions are introduced in Milestone 1 when the backend/web skeleton is created.

## Quick start

Prerequisites: Python 3.13+, Node.js 22+, pnpm 11+, Docker with Compose.

```bash
cp .env.example .env
make doctor
make infra-up
make infra-status
make check
```

Stop local services with:

```bash
make infra-down
```

## Repository commands

| Command | Purpose |
| --- | --- |
| `make doctor` | Validate required local tooling and configuration |
| `make infra-up` | Start PostgreSQL/PostGIS and Valkey |
| `make infra-status` | Verify local infrastructure health |
| `make infra-down` | Stop local infrastructure |
| `make check` | Run repository contract checks |
| `make ci` | Run the complete Milestone 0 validation flow |

## Documentation

Start with:

- `docs/architecture/system-overview.md`
- `docs/architecture/domain-boundaries.md`
- `docs/architecture/data-flow.md`
- `docs/api/conventions.md`
- `docs/security/threat-model.md`
- `docs/runbooks/local-development.md`
- `docs/oss-inventory.md`
- `docs/BUILD_LOG.md`

Architecture decisions live under `docs/adr/`.

## Product scope

The long-term product includes vehicle-compatible parking, inclusive stays, utilities, road services, community, messaging, reviews, travel programs, trust/safety, route-aware discovery, booking, and payments. Those domains are delivered in controlled milestones rather than simultaneously.

## Security

Never commit secrets. `.env` is ignored; `.env.example` contains names and safe local placeholders only. See `SECURITY.md` and `docs/security/`.

## Contribution model

Meaningful work happens on dedicated branches and through pull requests. See `CONTRIBUTING.md`.

## License

No repository-wide public license is granted by this README. Third-party notices and reuse provenance are tracked in `THIRD_PARTY_NOTICES.md` and `docs/oss-inventory.md`.
