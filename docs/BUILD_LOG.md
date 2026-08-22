# NomadGrid AI build log

This file is the durable build history for meaningful AI-assisted engineering work. It records scope, decisions, checks, failures discovered during implementation, known limitations, and work deliberately deferred. Chat history is not a source of truth.

## 2026-08-22 — Milestone 0 repository foundation

### Scope and implementation

Established the `shakeel-33-code/HaltIndia` repository as the GitHub home of the NomadGrid product/code namespace. Added repository governance, documentation structure, ADR conventions, local Docker infrastructure, PostgreSQL/PostGIS, Valkey, CI, environment conventions, security baseline, runbooks, OSS inventory and third-party notices.

### Decisions

- Modular monolith first, with service-ready domain boundaries.
- PostgreSQL/PostGIS is authoritative transactional/geospatial state.
- Valkey is ephemeral coordination only and was selected instead of current Redis releases because the project's permissive-license policy rejects the relevant Redis licensing options for the proprietary core.
- Feature work proceeds through milestone branches and pull requests rather than direct-to-main development.

### Acceptance

PR #1 was merged only after repository-contract and infrastructure checks were green.

---

## 2026-08-22 — Milestone 1 backend/web skeleton

### Scope and implementation

Added the runnable platform foundation:

- FastAPI runtime, Pydantic settings, SQLAlchemy async database engine and structured JSON logging.
- Request/correlation IDs, safe exception handling and baseline security headers.
- `/health/live`, `/health/ready` and `/v1/meta`.
- Alembic revision `0001` enabling PostGIS capability.
- Deterministic FastAPI OpenAPI export and generated TypeScript API client.
- Committed `uv.lock` and `pnpm-lock.yaml` with frozen dependency installs.
- Next.js App Router + TypeScript + Tailwind product shell, component tests and Playwright accessibility smoke.
- Docker images for API/web and full-stack Compose health checks.
- ADR-0011 through ADR-0014 plus API/database/local-development documentation.

### Failures discovered and corrected

- Ruff exposed formatting/import-order defects; source was fixed rather than lint rules weakened.
- Strict mypy exposed exception-handler callable variance; handler typing was corrected without blanket ignores.
- pnpm blocked required transitive lifecycle scripts; only the required packages were explicitly allowlisted rather than disabling the protection globally.
- Docker smoke exposed a CORS environment parsing problem; configuration was made explicit and deterministic.
- Vitest initially discovered Playwright specs; test discovery boundaries were corrected instead of disabling either suite.

### Quality contract

Backend format/lint/type/tests, empty-database migration, readiness integration, deterministic generated-client drift, frozen JS dependencies, web lint/type/unit/build/E2E, and Docker full-stack smoke became required CI gates.

### Deferred

Identity, profiles, vehicles, properties, listings, inventory, booking, payments, production OTel exporters, production error tracking and external providers remained unimplemented.

---

## 2026-08-22 — Milestone 2 identity, profiles and vehicles

### Scope and implementation

- Added a provider-neutral `Authenticator` port resolving requests to an `AuthPrincipal(issuer, subject, email)`.
- Production identity defaults fail closed until an approved managed OIDC adapter is supplied.
- Added a development-header authenticator restricted to local/test/development environments.
- Added canonical users uniquely mapped by `(auth_issuer, auth_subject)` with concurrency-safe bootstrap.
- Added many roles per one canonical user; traveller and host are self-activatable while privileged roles are not.
- Added profile/onboarding state, user-owned vehicles, privacy-minimized registration metadata and append-oriented audit records.
- Added `/v1/me` identity/profile/vehicle APIs with ownership isolation and not-found semantics for cross-user vehicle access.
- Added Alembic revision `0002` with users, roles, profiles, vehicles and audit records.
- Expanded the in-repository OpenAPI generator to support mutations, JSON bodies, path parameters, enum unions, 204 responses, caller headers/signals and structured API errors.
- Added ADR-0015 through ADR-0017 and updated architecture/database/security/runbook/API-client documentation.

### Failures discovered and corrected

- Ruff found formatting/import issues; code was corrected.
- The original generated client was GET-only; it was extended rather than duplicating frontend models by hand.
- The first path-parameter generator confused TypeScript template braces with OpenAPI placeholders; placeholder validation was narrowed to real path parameters.
- Generated OpenAPI/client drift correctly failed until deterministic output was synchronized; final CI returned to read-only drift checking.

### Acceptance

PR #3 was accepted only after repository, generated-contract, backend, database/integration, web and Docker jobs were green, including migration `0002 -> 0001 -> 0002` coverage.

### Deferred

Concrete OIDC vendor selection, KYC/verification, properties/listings, geospatial search, booking concurrency, payments and provider integrations remained outside the milestone.

---

## 2026-08-22 — Milestone 3 properties and typed parking listings

### Scope and implementation

- Added host-owned properties with structured address data and authoritative PostGIS `geography(Point,4326)` locations.
- Added the GiST spatial index used by later discovery queries.
- Added typed parking listings with explicit height, width, length, weight, gate-width and operational constraints instead of opaque JSON.
- Added explicit listing lifecycle states and kept listing verification state separate from lifecycle.
- Submission atomically transitions the listing and creates a pending verification case.
- Added provider-neutral listing-media metadata with server-generated listing-scoped storage keys; image bytes are not stored in PostgreSQL.
- Added moderator/admin review queue plus approve/reject operations with verification history and audit records.
- Added Alembic revision `0003` with property/listing/media/verification tables, constraints and indexes.
- Added integration tests for host authorization, PostGIS coordinate persistence, listing lifecycle, media registration, verification review, cross-user isolation, approval, publication and pause.
- Added ADR-0018 and updated root/API/database/domain/security documentation.

### Failures discovered and corrected

- Ruff rejected formatting, long SQL literals, unused imports and nested context-manager style; source was corrected instead of lint configuration weakened.
- The first media contract allowed caller-controlled storage keys; the API was hardened to generate storage keys server-side.
- The first submit flow left verification state unverified; lifecycle/verification/pending-review creation was made one transaction.
- Generated API artifacts drifted after the new routes; deterministic artifacts were synchronized and temporary write automation removed before final acceptance.

### Acceptance

PR #4's final accepted CI proved repository contract, generated contract, Ruff, strict mypy, API tests, clean migration to `0003`, integration tests, downgrade to `0002` and re-upgrade, web lint/type/test/build/E2E, and Docker full-stack smoke.

### Deferred

Concrete object-storage uploads and file-security processing, public geo search, route-aware search, inventory/availability, booking, payments, frontend host/admin workflows and concrete OIDC selection remained outside the milestone.

---

## 2026-08-22 — Milestone 4 geo search and vehicle compatibility

### Approved scope

Public PostGIS nearby and bounding-box parking discovery, deterministic vehicle hard-constraint compatibility, cursor pagination, privacy-aware public location projection, generated TypeScript query-parameter support, integration tests and documentation. Inventory, holds, booking, payments, route-corridor search and frontend map UX remain outside this milestone.

### Implementation

- Added the `search` domain with public nearby, viewport and listing-detail endpoints over existing PostGIS property geography.
- Public discovery includes only active properties whose parking listings are both `published` and verification `approved`.
- Nearby queries use `ST_DWithin` plus `ST_Distance`, deterministic `(distance, listing_id)` ordering, a 100 km maximum radius, a 100-item maximum page size and opaque cursor pagination.
- Bounding-box queries use PostGIS geography intersection and deterministic listing-ID cursor pagination for map viewport consumption.
- Public pre-booking results omit exact street addresses and round coordinates to three decimal places; exact property coordinates remain authoritative internally.
- Added a deterministic compatibility engine comparing vehicle height, width, length and weight against listing constraints plus vehicle width against gate width.
- Compatibility is tri-state: exceeded known constraints are `incompatible`; any required unknown data without an exceeded constraint is `unknown`; only fully-known passing constraints are `compatible`.
- Compatibility first scopes the vehicle to the authenticated owner, preserving cross-user vehicle privacy.
- Extended the in-repository OpenAPI TypeScript generator to support required and optional query parameters with `URLSearchParams`.
- Added unit tests for compatible/incompatible/unknown semantics and PostgreSQL/PostGIS integration tests for nearby search, cursor pagination, viewport search, privacy projection, publication filtering, ownership isolation and spatial-index presence.
- Added ADR-0019 and updated root/API/domain/security documentation.
- No database schema revision was required; Milestone 4 deliberately reuses the Milestone 3 `geography(Point,4326)` column and GiST index.

### Failures discovered and corrected

- The first nearby cursor query sent `NULL` cursor parameters inside a prepared SQL predicate. PostgreSQL/psycopg failed with `AmbiguousParameter` because the null bind type could not be inferred. The query now emits cursor predicates only when a validated cursor is present, removing the ambiguous bind and simplifying the no-cursor query plan.
- The initial bounding-box cursor used the same nullable-parameter pattern; it was hardened to emit the cursor predicate only when an actual cursor ID exists.
- Query-bearing endpoints exceeded the previous generated-client surface. The generator was extended rather than introducing manually duplicated TypeScript request models.
- Generated OpenAPI/client drift was synchronized once during implementation; temporary write workflows were removed before final acceptance so normal CI remains read-only.
- No test, type rule, spatial eligibility rule, ownership check, validation boundary or generated-contract gate was disabled to resolve failures.

### Quality contract

Milestone 4 CI requires:

- repository policy checks;
- deterministic OpenAPI/client regeneration and zero drift;
- frozen Python and pnpm installs;
- Ruff format/lint and strict mypy;
- API and compatibility unit tests;
- PostgreSQL/PostGIS + Valkey startup;
- clean migration to `head` and M0-M3 regression integration tests plus search integration tests;
- re-proof of the `0003 -> 0002 -> 0003` migration path because M4 adds no schema revision;
- web ESLint, TypeScript, Vitest, Next.js production build and Playwright Chromium accessibility smoke;
- Docker Compose validation, API/web builds, full-stack startup, migration, liveness/readiness and web HTTP smoke.

A fresh CI run on the final PR head is required before merge. Exact accepted run/head details belong in PR #5 once all jobs are green.

### Known limitations / intentionally deferred work

- Route-corridor search, detour calculations and external routing/geocoding providers are not implemented.
- Bounding boxes that wrap the antimeridian are not supported yet.
- Pre-booking coordinate coarsening is a privacy baseline, not the final policy for every resource category or jurisdiction.
- Search ranking is intentionally deterministic and simple; availability, price, reviews and learned ranking are future inputs after hard eligibility.
- Compatibility currently depends on host-entered parking constraints and traveller-entered vehicle dimensions. Future verification/freshness mechanisms must increase confidence before stronger safety claims are made.
- Inventory/availability, temporary holds and booking concurrency are the next domain milestone; payments remain later.
- A concrete production OIDC vendor remains unselected; production identity-required routes continue to fail closed.
- GitHub Actions major-version tags remain a supply-chain hardening item before production launch.
