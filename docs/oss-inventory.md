# Open-source inventory

## Reuse policy

Prefer MIT, BSD-2-Clause, BSD-3-Clause, and Apache-2.0. Unknown-license code is not copied. AGPL/GPL/FSL/source-available/restrictive code requires explicit approval before entering the proprietary core.

## Milestone 0 runtime/tool dependencies

| Project | Version/reference | License posture | NomadGrid use | Code copied? |
| --- | --- | --- | --- | --- |
| PostgreSQL | 18 image line | PostgreSQL License | local authoritative DB runtime | No |
| PostGIS | 3.6 image line | GPL-2.0-or-later project components; used as external database extension/runtime, not copied into proprietary source | geospatial database extension | No |
| Valkey | 9.1.1 | BSD-3-Clause | local ephemeral cache/coordination/broker | No |
| Docker PostGIS image | `postgis/postgis:18-3.6-alpine` | upstream image/project notices apply | local DB container | No |
| GitHub Actions checkout/setup-python | workflow action major tags | upstream licenses apply | CI bootstrap | No |

## Engineering references — no copied code in Milestone 0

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

For every future copied component, record exact commit/tag, paths/patterns copied, modifications, and notice obligations before merge.
