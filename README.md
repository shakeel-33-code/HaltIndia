# NomadGrid

NomadGrid is a location- and route-aware marketplace operating system for road travellers, developed in the `shakeel-33-code/HaltIndia` repository.

## Current baseline

**Milestone 30 — Production Experience & Release Hardening** is the current product baseline. The API implementation version is `0.30.0`.

The repository now contains the platform foundations and post-pilot capabilities for managed identity, traveller profiles and vehicles, verified parking and inclusive stays, route-aware discovery, shared inventory and bookings, pricing/payments/refunds, reviews/messaging/notifications, route services and freshness, community and safety, travel programs, journey intelligence, regional policy and expansion, membership, professional-host operations, multi-corridor operations, safety check-ins/incidents, subscription billing, controlled field-pilot execution, production-integration readiness, and the production web experience.

M30.1 is a release-acceptance stabilization pass. It does not invent production credentials or claim field evidence. Its purpose is to keep the executable release gates synchronized with the actual repository baseline.

## Architecture

```text
Next.js Web
    |
REST /v1
    |
FastAPI modular monolith
    |
    +-- managed OIDC -> canonical identity -> roles/profiles/vehicles
    +-- properties -> parking + inclusive stays -> verification/media
    +-- bookable resources -> inventory -> holds/allocations/bookings
    +-- pricing/commercial policy -> payments/refunds/finance
    +-- reviews + private messaging + notification outbox/workers
    +-- route services + journey routing/cache/failover/offline support
    +-- community + safety alerts/check-ins/incidents
    +-- travel programs + partners
    +-- membership + subscription billing
    +-- professional-host organizations/inventory/finance
    +-- corridor activation/evidence/economics/policy/expansion
    +-- multi-corridor operations + controlled field-pilot evidence
    +-- production integration/readiness controls
    |
PostgreSQL + PostGIS <-- authoritative marketplace/trust/financial state
Valkey               <-- ephemeral coordination/cache/rate limiting
```

The application remains a modular monolith. PostgreSQL/PostGIS owns durable marketplace, trust, commercial and operational state. Valkey is not a system of record.

## Product surfaces

The web application includes the production journey-first home experience, journey planning, stays and listing detail, bookings and checkout, membership, safety, professional-host and finance workspaces, operations, launch/readiness, pilot and field-pilot surfaces. The product blueprint in `docs/product/UI_UX_PRODUCTION_BLUEPRINT.md` remains the source for the broader target traveller/host/operator experience.

## Quick start

```bash
cp .env.example .env
make doctor
make infra-up
make backend-sync
make migrate
make api-client
make web-install
```

API: `cd backend && uv run uvicorn nomadgrid.app:app --reload`

Web: `corepack pnpm --filter @nomadgrid/web dev`

Operational endpoints: `/health/live`, `/health/ready`. Versioned APIs begin at `/v1`.

## Release acceptance

Use the full local release gate before treating a commit as releasable:

```bash
make release-preflight
```

The gate verifies repository contracts, release-gate drift, frozen backend/web installs, PostgreSQL/PostGIS and Valkey readiness, migration upgrade plus current one-step rollback compatibility, generated OpenAPI/TypeScript client drift, Ruff, mypy, backend tests, frontend lint/type/tests/build and Playwright.

GitHub CI mirrors the same baseline and wires integration coverage through the latest milestone integration test present in the repository. `scripts/release_contract.py` fails when milestone integration tests or the current migration rollback fall out of the release gates.

A configured gate is not evidence of a successful run. Record the exact commit SHA and execution environment when `make release-preflight` or hosted CI completes successfully. See `docs/runbooks/production-experience-release.md`.

## Production configuration and privacy

Production startup fails closed when development authentication, fake payments or local object storage are selected, and requires reviewed production provider configuration such as OIDC, HTTPS routing and S3-backed storage. Production secrets belong in deployment secret storage and must never be committed.

Telemetry must not capture bearer tokens, payment/webhook signatures, private booking messages, exact sensitive host addresses, arrival instructions or provider/storage credentials.

Real managed OIDC clients, payment/routing/storage credentials, reviewed regional policy evidence, corridor configuration, real supply and field-pilot evidence remain deployment/operator inputs. They are intentionally not fabricated in source control.

## Quality commands

- `make check` — repository contract
- `make release-contract` — release-gate synchronization contract
- `make backend-check` — Ruff format/lint, strict mypy and pytest
- `make web-check` — ESLint, TypeScript, component tests and production build
- `make web-e2e` — Playwright
- `make migration-check` — current migration-head one-step rollback and re-upgrade
- `make api-client-check` — regenerate and reject OpenAPI/TypeScript drift
- `make release-preflight` — complete local release acceptance path

GitHub workflow actions are pinned to immutable commit SHAs and the repository contract rejects mutable remote Action references.

## Documentation

Architecture decisions: `docs/adr/`

System/domain architecture: `docs/architecture/`

Database: `docs/database/`

Security: `docs/security/`

Product blueprint: `docs/product/UI_UX_PRODUCTION_BLUEPRINT.md`

Operational runbooks: `docs/runbooks/`

Production experience/release review: `docs/runbooks/production-experience-release.md`

OSS provenance: `docs/oss-inventory.md`

Build history: `docs/BUILD_LOG.md`

## Release boundary

The repository can provide executable software and acceptance controls, but source code alone cannot prove production readiness. Final release still requires successful executable acceptance, production-provider configuration, deployment review, and real corridor/operator evidence where the launch decision depends on those inputs.
