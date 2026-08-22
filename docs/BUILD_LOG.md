# NomadGrid AI build log

This file is the durable build history for meaningful AI-assisted engineering work. It records scope, decisions, checks, failures discovered during implementation, known limitations, and work deliberately deferred. Chat history is not a source of truth.

## 2026-08-22 — Milestone 0 repository foundation

Established `shakeel-33-code/HaltIndia` as the GitHub home of the NomadGrid product/code namespace. Added repository governance, ADR conventions, documentation structure, Docker local infrastructure, PostgreSQL/PostGIS, Valkey, CI, environment conventions, security baseline, runbooks, OSS inventory and third-party notices.

Key decisions: modular monolith first; PostgreSQL/PostGIS is authoritative transactional/geospatial state; Valkey is ephemeral coordination only; milestone work proceeds through branches and pull requests. PR #1 merged after the repository/infrastructure contract passed.

---

## 2026-08-22 — Milestone 1 backend/web skeleton

Added the runnable platform foundation: FastAPI, Pydantic settings, async SQLAlchemy, structured JSON logging, request/correlation IDs, safe error handling, security headers, `/health/live`, `/health/ready`, `/v1/meta`, Alembic `0001`, deterministic OpenAPI export and generated TypeScript client, frozen `uv.lock`/`pnpm-lock.yaml`, Next.js + TypeScript + Tailwind, Vitest/Playwright coverage, Docker API/web images and full-stack Compose smoke.

Failures corrected rather than bypassed included Ruff formatting/import issues, strict-mypy exception-handler variance, pnpm lifecycle-script policy, CORS environment parsing and Vitest/Playwright discovery overlap. The resulting CI contract covers backend format/lint/type/tests, migrations, generated-contract drift, web lint/type/test/build/E2E and Docker smoke.

---

## 2026-08-22 — Milestone 2 identity, profiles and vehicles

Added a provider-neutral `Authenticator` boundary and `AuthPrincipal(issuer, subject, email)`. Production auth fails closed until a managed OIDC adapter is configured; local header auth is non-production only. Added canonical users keyed by `(auth_issuer, auth_subject)`, multi-role accounts, profiles/onboarding, owned vehicles, privacy-minimized registration metadata, audit records and Alembic `0002`.

Expanded the generated TypeScript client from GET-only support to mutations, JSON bodies, path parameters, enum unions, 204 responses, caller headers/signals and structured API errors. Ownership isolation prevents cross-user vehicle disclosure. Ruff issues, generated-client limitations and path-placeholder generation bugs were corrected without weakening gates.

---

## 2026-08-22 — Milestone 3 properties and typed parking listings

Added host-owned properties with structured address data, authoritative PostGIS `geography(Point,4326)` and GiST index. Added typed parking listings with explicit physical constraints and operational attributes, a listing lifecycle separate from verification state, moderator/admin review history, server-generated media storage keys, media metadata and Alembic `0003`.

Submission atomically moves a listing into review and creates its pending verification case. Ownership and reviewer authorization are enforced in SQL/application policy. Initial client-controlled media keys and incomplete submit/verification coupling were corrected before acceptance. Concrete object upload/security processing remained deferred.

---

## 2026-08-22 — Milestone 4 geo search and vehicle compatibility

Added public PostGIS nearby and bounding-box parking search, deterministic cursor pagination and published/approved eligibility filtering. Pre-booking responses omit exact street addresses and coarsen coordinates. Added deterministic vehicle compatibility with `compatible`, `incompatible` and conservative `unknown` states; missing physical constraints are never interpreted as unlimited clearance.

The first nullable cursor predicate caused PostgreSQL/psycopg `AmbiguousParameter`; SQL now emits cursor predicates only when a validated cursor exists. The TypeScript generator was extended for query parameters. Milestone 4 required no schema revision and reused the Milestone 3 PostGIS/GiST foundation. PR #5 merged only after the complete read-only CI contract was green.

---

## 2026-08-22 — Milestone 5 inventory, availability and temporary holds

### Approved scope

Reservable inventory units, property-local recurring availability, explicit exceptions, temporary holds, idempotency, PostgreSQL-enforced overlap prevention, expiry semantics independent of workers, ownership isolation, migration `0004`, generated client updates and concurrency/integration coverage. Confirmed bookings, payments, pricing and checkout UI remain outside this milestone.

### Implementation

- Added `inventory_units` beneath parking listings so one listing may expose one or many independently reservable units.
- Added validated IANA timezone metadata to properties. Weekly availability rules are interpreted in property-local civil time while allocations use timezone-aware absolute instants.
- Added recurring weekly availability rules plus explicit available/unavailable exceptions; unavailable overlapping exceptions take precedence.
- Added public availability evaluation restricted to active inventory under active-property, published, verification-approved listings.
- Added ten-minute temporary traveller holds with future-start validation, a bounded seven-day requested period, owner-scoped read/release operations and user-scoped idempotency keys.
- Added generated half-open `tstzrange(starts_at, ends_at, '[)')` allocation periods and a partial GiST exclusion constraint on `(inventory_unit_id WITH =, occupied_period WITH &&)` for active holds. PostgreSQL is therefore the final arbiter of overlapping allocations even when requests race.
- Stale active holds are transitioned to expired during availability/hold operations before conflict evaluation. Correctness does not depend on Celery or Valkey; a future cleanup worker is operational hygiene only.
- Added `btree_gist` for UUID equality in the exclusion constraint, Alembic revision `0004`, and tested rollback/re-upgrade `0004 -> 0003 -> 0004`.
- Added unit tests for timezone-aware recurring/exception behavior and integration tests for host/traveller ownership isolation, idempotency, release/reallocation, blackouts and a 50-way concurrent overlapping allocation race that must result in exactly one successful active hold.
- Added ADR-0020 and updated root/API/domain/database/security documentation plus generated OpenAPI/TypeScript client output.

### Failures discovered and corrected

- Ruff format/lint exposed new-source formatting, UTC-alias, FastAPI query-annotation and long-SQL issues; source was corrected without weakening the configured gates or adding blanket ignores.
- The first `0004` downgrade attempted an unsupported Alembic generic constraint type for a PostgreSQL exclusion constraint. Downgrade now uses explicit PostgreSQL `ALTER TABLE ... DROP CONSTRAINT`, and CI re-proves the full rollback path.
- One hosted runner segfaulted inside `uv sync --frozen` after package installation. It was treated as transient infrastructure and was not used to waive the requirement for a fresh green run.
- Temporary milestone-only write workflows used during deterministic artifact/style synchronization were removed before final acceptance; normal CI remains read-only.

### Quality contract

Milestone 5 acceptance requires repository policy, frozen dependency installs, deterministic OpenAPI/client regeneration with zero drift, Ruff format/lint, strict mypy, API/compatibility/availability unit tests, PostgreSQL/PostGIS + Valkey startup, clean migration to head, all M0–M4 regression integration tests, Milestone 5 inventory/concurrency integration tests, `0004 -> 0003 -> 0004` rollback/re-upgrade, web ESLint/TypeScript/Vitest/Next.js/Playwright checks and Docker full-stack startup/liveness/readiness/web smoke.

### Known limitations / intentionally deferred work

- Holds are not confirmed bookings and carry no authoritative price/payment state.
- Booking confirmation must preserve the database-authoritative allocation invariant and must not replace it with application-only or cache-only locking.
- Advanced inventory policies such as lead time, buffers, minimum stay and pricing calendars remain later work.
- Concrete managed OIDC, payment/refund/payout processing, notifications, route-provider integrations, real object-storage processing and user-facing booking/checkout screens remain unimplemented.
- GitHub Actions major-version tags remain a production supply-chain hardening item before launch.
