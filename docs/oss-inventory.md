# Open-source inventory

## Reuse policy

Prefer MIT, BSD-2-Clause, BSD-3-Clause, and Apache-2.0. Unknown-license code is not copied. AGPL/GPL/FSL/source-available/restrictive code requires explicit approval before entering the proprietary core.

## Runtime and build dependencies in the repository

The entries below are dependencies or external runtimes, not copied third-party source. Exact transitive package versions are captured by `backend/uv.lock` and `pnpm-lock.yaml`.

| Project | Version/reference | License posture | NomadGrid use | Code copied? |
| --- | --- | --- | --- | --- |
| PostgreSQL | 18 image line | PostgreSQL License | authoritative DB runtime | No |
| PostGIS | 3.6 image line | GPL-2.0-or-later project components; external database extension/runtime, not copied into proprietary source | geospatial database extension | No |
| Valkey | 9.1.1 | BSD-3-Clause | ephemeral cache/coordination/Celery broker | No |
| FastAPI | locked in `backend/uv.lock` | MIT | API framework | No |
| SQLAlchemy | locked in `backend/uv.lock` | MIT | persistence toolkit | No |
| Alembic | locked in `backend/uv.lock` | MIT | schema migration tooling | No |
| Pydantic / pydantic-settings | locked in `backend/uv.lock` | MIT | validation/configuration | No |
| Celery | locked in `backend/uv.lock` | BSD-3-Clause | notification worker/scheduler orchestration | No |
| redis-py | locked in `backend/uv.lock` | MIT | Redis-protocol transport used by Celery against Valkey | No |
| Kombu / AMQP / billiard / vine | locked transitively in `backend/uv.lock` | permissive upstream licenses | Celery runtime dependencies | No |
| Next.js | 16.3.0 | MIT | web framework | No |
| React | 19.2.3 | MIT | web UI runtime | No |
| Tailwind CSS | locked in `pnpm-lock.yaml` | MIT | styling framework | No |
| Playwright | 1.62.1 | Apache-2.0 | browser smoke/accessibility tests | No |
| Vitest | locked in `pnpm-lock.yaml` | MIT | component/unit tests | No |
| Docker PostGIS image | `postgis/postgis:18-3.6-alpine` | upstream image/project notices apply | local DB container | No |
| GitHub Actions checkout/setup-python/setup-node | workflow action major tags | upstream licenses apply | CI bootstrap | No |

## Milestone 8 reuse

Milestone 8 adds Celery with its Redis-protocol transport so notification projection/delivery can run asynchronously against the existing Valkey service. Celery/Valkey is coordination only; PostgreSQL remains authoritative for outbox intent and delivery state. No Celery, Redis, messaging, review, or notification source code is copied into NomadGrid. The M8 review, booking-chat, outbox and notification implementation is NomadGrid-owned code built on the existing FastAPI/SQLAlchemy/PostgreSQL stack.

The first lock synchronization resolved Celery 5.6.3 and redis-py 6.4.0 together with Celery's standard permissively licensed transitive runtime dependencies. The checked-in `backend/uv.lock` is the exact version source of truth for merge/release.

## Prior reuse posture

Milestones 2–7 introduced domain implementation code on the approved framework stack and did not copy third-party marketplace source. No identity-provider SDK is present because the concrete managed OIDC provider remains intentionally undecided. Milestone 7 implemented the Razorpay test adapter directly with the existing `httpx` dependency plus standard-library HMAC rather than adding a provider SDK.

## Engineering references — no copied code

| Repository | Role | License / restriction note |
| --- | --- | --- |
| `fastapi/full-stack-fastapi-template` | primary engineering reference | MIT |
| `shadcn-ui/ui` | future web component source | MIT |
| `vintasoftware/nextjs-fastapi-template` | integration reference | MIT |
| `TheSoftwareHouse/expo-starter-boilerplate` | mobile architecture reference | MIT |
| `bhanu87777/BookIt-Appointment-Booking-System` | booking-concurrency concept reference | MIT |
| `medusajs/medusa` | commerce/workflow architecture reference | core permissive areas only; enterprise paths require separate review |
| `django-oscar/django-oscar` | commerce domain-pattern reference | BSD-3-Clause |
| Cal.com | UX/concept reference only | AGPL/open-core constraints; do not copy into private core by default |
| pretix | operational concept reference only | AGPL + additional terms; do not copy by default |
| Saleor Storefront | concept reference only | FSL terms; license review required |

No shadcn/ui source component has been copied yet. When source-owned components are introduced, this inventory must record exact upstream version/commit, file paths, modifications and notice obligations before merge.
