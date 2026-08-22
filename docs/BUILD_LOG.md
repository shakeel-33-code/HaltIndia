# NomadGrid AI build log

This log records meaningful AI-assisted changes, commands/checks, decisions, problems, risks and intentionally deferred work.

## 2026-08-22 — Milestone 0 foundation

Repository foundation, governance, Docker PostgreSQL/PostGIS + Valkey, CI, ADRs, security/runbook/OSS documentation established. PR #1 merged with green repository-contract and infrastructure jobs.

## 2026-08-22 — Milestone 1 backend/web skeleton

### Approved scope

FastAPI + Next.js skeleton, PostgreSQL/PostGIS migration, generated OpenAPI TypeScript client, health/readiness, Docker and expanded CI. No identity/listing/booking/payment implementation.

### Implementation

- Added typed FastAPI runtime, settings, structured JSON logging, request/correlation IDs, safe exception handling and security headers.
- Added `/health/live`, `/health/ready`, `/v1/meta`.
- Added SQLAlchemy async engine and Alembic revision `0001` for PostGIS capability.
- Added Next.js/Tailwind NomadGrid product shell and component test.
- Added deterministic OpenAPI export/client generator.
- Expanded local commands and Docker Compose with API/web services.
- Added ADR-0011 through ADR-0014 and updated database/local-development docs.

### CI feedback and corrections

- Initial backend CI exposed three Ruff formatting differences; source was reformatted rather than weakening the formatting gate.
- A second pass exposed import-order lint errors; imports were corrected rather than disabling `I` rules.
- Strict mypy exposed Starlette's exception-handler callable variance. The handler accepts the base `Exception` type while FastAPI still registers it specifically for `RequestValidationError`; no type ignore was added.
- pnpm 11 correctly rejected unapproved lifecycle scripts for `esbuild` and `unrs-resolver`. They are explicitly allowlisted in `pnpm-workspace.yaml` instead of globally allowing dependency build scripts.

### Build-agent environment observed

Python 3.13.5, Node 22.16.0 and uv 0.10.0 were available. pnpm and Docker were not available; outbound package-registry DNS was unavailable. Therefore dependency installation/build/test claims come from GitHub Actions, not the build agent.

### Known risks / TODOs

- Authentication and authorization are intentionally absent until Milestone 2.
- Valkey is not consulted by current application endpoints.
- OpenAPI generator supports the M1 contract subset and intentionally fails on unsupported shapes.
- Production observability exporters/Sentry are not configured yet; logs and correlation primitives exist.
- GitHub Actions major tags remain a hardening TODO; immutable SHA pinning is planned before production launch.
