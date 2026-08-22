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

## 2026-08-22 — Milestone 2 identity, profiles and vehicles

### Approved scope

Managed-auth architecture without a custom authentication protocol, one canonical user with multiple roles, traveller/host profile foundations, vehicle profiles, audit records, migration `0002`, ownership authorization primitives, versioned REST APIs, generated TypeScript client coverage, and integration tests. Properties/listings, KYC, maps, bookings and payments remain outside this milestone.

### Implementation

- Added a provider-neutral `Authenticator` port resolving requests to `AuthPrincipal(issuer, subject, email)` while keeping identity-provider SDK/payload details outside domain code.
- Added a fail-closed production default: requests requiring identity return `AUTH_PROVIDER_NOT_CONFIGURED` until a managed provider adapter is supplied.
- Added a header-based development authenticator only for local/test/development environments; application startup refuses this mode outside non-production.
- Added canonical `users` identity mapping keyed uniquely by `(auth_issuer, auth_subject)` and concurrency-safe first-login bootstrap using PostgreSQL `ON CONFLICT`.
- Added separate `user_roles` storage so one account can simultaneously be traveller and host; only traveller/host are self-activatable in this milestone.
- Added one-to-one profile storage and profile onboarding state.
- Added user-owned vehicle profiles with compatibility-critical dimensions and database constraints.
- Minimized registration data to country plus a short suffix; full vehicle registration numbers/documents are intentionally not retained.
- Added append-oriented audit records for user bootstrap, role activation, profile updates and vehicle lifecycle events without logging sensitive payloads.
- Added request-scoped async SQLAlchemy sessions and stable `ApiError` handling for expected domain/auth failures.
- Added `/v1/me/bootstrap`, `/v1/me`, `/v1/me/roles`, `/v1/me/profile`, and owned vehicle CRUD/archive APIs.
- Added cross-user ownership isolation: another user's vehicle is returned as `VEHICLE_NOT_FOUND`, avoiding resource-existence disclosure.
- Added Alembic revision `0002` for users, roles, profiles, vehicles and audit records, with FK ownership, checks and indexes.
- Expanded the in-repository OpenAPI generator from GET-only operations to GET/POST/PATCH/DELETE, JSON bodies, path parameters, typed enum unions, 204 responses, caller-provided headers/signals and structured `NomadGridApiError` responses.
- Regenerated and committed OpenAPI + TypeScript client output. The final CI workflow is read-only again and rejects contract drift.
- Added ADR-0015 through ADR-0017 plus database, threat-model, domain-boundary, local-development, API-client, API app and OSS documentation updates.

### Integration behavior covered

`backend/tests/test_identity_integration.py` exercises:

- first bootstrap creates one traveller identity;
- repeated bootstrap is idempotent and preserves the same NomadGrid user ID;
- the same account can activate host without creating a duplicate user;
- profile updates persist and advance onboarding state;
- vehicle creation stores physical compatibility data;
- a different authenticated user cannot read another user's vehicle;
- the owner can read/archive a vehicle and archived vehicles disappear from active APIs;
- managed authentication fails closed when no production provider adapter is configured.

Database CI also executes the existing PostGIS readiness integration test, migrates an empty database to `head`, downgrades from `0002` to `0001`, and upgrades again.

### Failures discovered and corrected during implementation

- Ruff exposed formatting/import-order violations in newly added modules. Source formatting/import boundaries were corrected; Ruff rules were not weakened.
- The original generated client supported only GET endpoints and therefore could not satisfy Milestone 2 profile/vehicle mutations. The generator was intentionally extended rather than manually maintaining duplicate TypeScript models/methods.
- The first path-parameter implementation incorrectly treated TypeScript template-literal braces as unresolved OpenAPI placeholders. The validation was narrowed to actual `{parameter_name}` placeholders and generation then succeeded for vehicle resource routes.
- Generated OpenAPI/client drift correctly failed CI while the new API contract was not committed. A one-time branch synchronization job produced the deterministic generated output, after which write permissions and auto-commit behavior were removed and the normal read-only drift gate restored.
- No test, type rule, migration gate, validation rule or authorization check was disabled to resolve these failures.

### Commands/checks represented by the Milestone 2 CI contract

Backend:

- `uv sync --frozen`
- `ruff format --check .`
- `ruff check .`
- `mypy src`
- `pytest tests/test_app.py`

Database/domain integration:

- `docker compose up -d --wait postgres valkey`
- `alembic upgrade head`
- `pytest tests/test_readiness_integration.py tests/test_identity_integration.py`
- `alembic downgrade 0001`
- `alembic upgrade head`

Generated contract:

- regenerate FastAPI OpenAPI and TypeScript API client;
- `pnpm install --frozen-lockfile`;
- `git diff --exit-code` on backend lock, pnpm lock, OpenAPI and generated client.

Web/system regression gates remain unchanged from Milestone 1: ESLint, TypeScript, Vitest, Next.js production build, Playwright Chromium accessibility smoke, Docker Compose validation/build/start, migration and API/web HTTP smoke.

### Acceptance status

PR #3 was accepted only after the complete read-only CI contract passed on its final reviewed head.

### Known limitations / intentionally deferred work

- A concrete managed OIDC vendor is intentionally not selected or integrated yet. Production identity-required endpoints fail closed until that adapter exists.
- The local development authenticator is not a production authentication mechanism.
- Identity verification/KYC remains a separate future trust domain; there is no generic `is_verified` flag.
- Properties/listings/inventory, geospatial search, booking concurrency and payments were intentionally deferred to later milestones.
- Vehicle verification evidence is not implemented; physical profile data is distinct from future verification state.
- Audit records are append-oriented application records but immutable-storage/retention controls will be strengthened with production infrastructure.
- GitHub Actions still use upstream major-version action tags; immutable SHA pinning remains required production hardening.
- No new third-party runtime dependency or copied OSS source was introduced in Milestone 2.

## 2026-08-22 — Milestone 3 properties and typed parking listings

### Approved scope

Host-owned properties, typed parking listings, media-upload metadata foundation, host listing workflow, separate listing verification states, moderator/admin review, migration `0003`, API/client updates, security documentation and integration coverage. Public search, availability, booking, payments and concrete object-storage providers remain outside the milestone.

### Implementation

- Added a property domain scoped to authenticated hosts, with structured address data and authoritative PostGIS `geography(Point,4326)` location.
- Added a GiST spatial index so Milestone 4 can build nearby and geospatial queries without changing location ownership.
- Added typed parking listings attached to properties. Compatibility-critical maximum height, width, length, weight and gate width are explicit fields rather than opaque JSON.
- Added parking operational attributes for covered/paved space, lighting, CCTV, EV charging, 24-hour access and access instructions.
- Added explicit listing lifecycle states: draft, submitted, under-review, approved, rejected, published, paused and archived.
- Kept verification state separate from listing lifecycle. Submission atomically changes verification to `pending` and appends a pending verification case; moderator/admin decisions append approved/rejected review records.
- Added host ownership isolation for property/listing reads and mutations with not-found semantics for cross-user resources.
- Added provider-neutral listing-media metadata. NomadGrid generates storage keys server-side; clients cannot choose arbitrary object keys. PostgreSQL stores metadata only and never stores image bytes.
- Added moderator/admin review queue and approve/reject endpoints. Reviewer decisions are recorded in verification history and audit records.
- Added Alembic revision `0003` with property/listing/media/verification tables, FK ownership, state/dimension constraints, indexes and tested downgrade back to `0002`.
- Added supply-domain integration tests covering host-role enforcement, property creation, PostGIS coordinate round-trip, listing creation, media registration, pending verification, invalid pre-approval publication, cross-user isolation, admin review, approval, publication and pause.
- Regenerated OpenAPI and the TypeScript client after extending the API surface. Final CI remains read-only and checks generated-artifact drift.
- Added ADR-0018 and updated root/API/database/domain/security documentation to match implemented behavior.

### Failures discovered and corrected during implementation

- Ruff formatting checks initially rejected new migration/router/test files. Files were formatted; formatting rules were not disabled.
- Ruff lint then exposed long SQL literals, unused FastAPI imports and nested context-manager style. Queries/imports/tests were corrected rather than weakening lint configuration.
- The initial media-registration request allowed a caller-provided storage key. This was tightened before acceptance: NomadGrid now derives a unique listing-scoped storage key from the server-generated media UUID and validated MIME type.
- The initial listing submission changed lifecycle state without changing verification state. Submission was made atomic so lifecycle becomes `submitted`, verification becomes `pending`, and a pending verification case is created in the same transaction.
- Generated OpenAPI/client output drifted after the new supply routes and hardened media request shape. A temporary milestone-only synchronization workflow regenerated deterministic output and was removed before final acceptance so the normal CI workflow retains read-only repository permissions.
- No test, type rule, authorization rule, validation constraint or migration gate was disabled to resolve these failures.

### Milestone 3 CI contract

Backend:

- `uv sync --frozen`
- `ruff format --check .`
- `ruff check .`
- `mypy src`
- API unit tests

Database/domain integration:

- PostgreSQL/PostGIS + Valkey startup
- `alembic upgrade head` from an empty database
- readiness, identity and supply-domain integration tests
- `alembic downgrade 0002`
- `alembic upgrade head`

Generated contract:

- deterministic FastAPI OpenAPI + TypeScript client regeneration
- frozen pnpm install
- zero generated-artifact drift

Web/system regression gates remain: ESLint, TypeScript, Vitest, Next.js production build, Playwright Chromium accessibility smoke, Docker Compose validation/build/start, migration and API/web HTTP smoke.

### Known limitations / intentionally deferred work

- `listing_media.state=registered` means metadata has been registered only; it does not claim an object exists or has passed security processing.
- Concrete S3/R2/GCS/Azure presigned uploads, file-signature validation, malware scanning, EXIF removal, image validation/compression, moderation and duplicate detection remain future provider/worker work.
- Listing approval is not universal identity, property-control, business or vehicle verification.
- Public geospatial discovery, vehicle compatibility filtering and ranking are Milestone 4 work.
- Inventory/availability, holds and booking concurrency are Milestone 5 work.
- Payments/refunds/payouts remain Milestone 6.
- User-facing host/admin web workflows remain intentionally deferred; this milestone establishes the authoritative domain/API boundary first.
- Concrete managed OIDC selection remains outstanding; production authentication continues to fail closed.
- GitHub Actions major-version tags remain a production supply-chain hardening item.

### Acceptance status

PR #4 must receive a fresh fully green read-only CI run on the final documentation head before merge. The exact accepted run ID and head SHA will be recorded in the PR description after every implemented-scope job passes.
