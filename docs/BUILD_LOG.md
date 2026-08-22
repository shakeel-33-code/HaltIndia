# NomadGrid AI build log

This log records meaningful AI-assisted changes, commands/checks, decisions, problems, risks and intentionally deferred work.

## 2026-08-22 — Milestone 0 foundation

Repository foundation, governance, Docker PostgreSQL/PostGIS + Valkey, CI, ADRs, security/runbook/OSS documentation established. PR #1 merged with green repository-contract and infrastructure jobs.

## 2026-08-22 — Milestone 1 backend/web skeleton

### Approved scope

FastAPI + Next.js skeleton, PostgreSQL/PostGIS migration, generated OpenAPI TypeScript client, health/readiness, Docker and expanded CI. No identity/listing/booking/payment implementation.

### Implementation

- Added typed FastAPI runtime, environment settings, structured JSON logging, request/correlation IDs, safe exception handling and security headers.
- Added `/health/live`, `/health/ready`, and `/v1/meta`.
- Added SQLAlchemy async database engine and Alembic revision `0001` for PostGIS capability.
- Added deterministic OpenAPI export and generated TypeScript API client with committed `openapi.json`.
- Added committed `uv.lock` and `pnpm-lock.yaml`; CI and Docker now use frozen dependency installs.
- Added Next.js App Router + Tailwind NomadGrid product shell, component test, and Playwright Chromium product-shell/accessibility smoke tests.
- Added Docker images for API and web plus full-stack Compose health checks.
- Added ADR-0011 through ADR-0014, updated database/local-development documentation, and expanded OSS inventory.
- CI retains read-only repository permissions; generated artifacts are regenerated and checked for drift rather than modified by the final quality gate.

### Failures discovered and corrected during implementation

- Ruff initially exposed formatting and import-order failures; source was corrected rather than weakening lint/format rules.
- Strict mypy exposed Starlette exception-handler callable variance. The handler accepts the base `Exception` type while registration remains specific; no blanket ignore was added.
- pnpm 11 blocked transitive lifecycle scripts for `esbuild` and `unrs-resolver`; only those two required package builds are explicitly allowlisted with `allowBuilds`.
- Full-stack Docker smoke exposed Pydantic Settings treating a list-valued CORS environment variable as JSON. The environment contract is now a comma-separated string translated to a list at the application boundary.
- Vitest initially discovered Playwright E2E specs. Unit-test discovery is now explicitly scoped to `src/**/*.test.{ts,tsx}` rather than disabling either suite.
- The first CI phase generated missing dependency lockfiles. The final workflow was then tightened to frozen installs and deterministic generated-artifact drift detection.

### Commands/checks represented by the accepted CI contract

Backend:

- `uv sync --frozen`
- `ruff format --check .`
- `ruff check .`
- `mypy src`
- `pytest tests/test_app.py`

Database/integration:

- `docker compose up -d --wait postgres valkey`
- `alembic upgrade head` from an empty database
- `pytest tests/test_readiness_integration.py`
- `alembic downgrade base`
- `alembic upgrade head`

Generated contract:

- `uv sync --frozen`
- regenerate OpenAPI + TypeScript client
- `pnpm install --frozen-lockfile`
- `git diff --exit-code` on lockfiles/OpenAPI/generated client

Web:

- `pnpm install --frozen-lockfile`
- ESLint
- TypeScript `--noEmit`
- Vitest component test
- Next.js production build
- Chromium installation
- Playwright product-shell and baseline accessibility smoke tests

System:

- `docker compose config --quiet`
- Docker build for API and web
- full-stack `docker compose up -d --wait`
- Alembic migration inside the API container
- API liveness/readiness HTTP smoke
- web HTTP smoke
- clean Compose teardown

### Verified CI result

GitHub Actions run **#12** (`32541498535`) on commit `e59679998221ea637ba370bd7321cac31486a35b` completed every implemented-scope job successfully before this documentation-only record was added:

- repository-contract: PASS
- generated-contract: PASS
- backend-quality: PASS
- database-integration: PASS
- web-quality: PASS
- docker-smoke: PASS

The final documentation commit must itself receive the same green CI contract before PR #2 is considered mergeable.

### Build-agent environment observed

Python 3.13.5, Node 22.16.0 and uv 0.10.0 were available. pnpm and Docker were not available and outbound package-registry DNS was unavailable in the build-agent container. Authoritative dependency installation, Docker and browser validation therefore came from GitHub Actions rather than being falsely reported as local execution.

### Known limitations / intentionally deferred work

- Authentication and authorization are intentionally absent until Milestone 2.
- User/profile/vehicle/property/listing/inventory/booking/payment schemas do not exist yet.
- Valkey is available as ephemeral infrastructure but is not consulted by current application endpoints.
- The OpenAPI generator intentionally supports the small Milestone 1 contract surface and fails on unsupported schema shapes; it should be replaced with a mature permissive generator when API complexity justifies it.
- Production OpenTelemetry exporters and Sentry-equivalent error tracking are not wired yet; structured logs and correlation primitives exist.
- GitHub Actions currently use upstream major-version action tags; immutable SHA pinning remains a hardening item before production launch.
- No external maps, payment, KYC, email, SMS or push provider is integrated in this milestone.
