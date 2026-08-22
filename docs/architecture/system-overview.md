# System overview

## Architectural style

NomadGrid begins as a modular monolith with explicit domain boundaries and service-ready interfaces. The goal is to keep transactions and cross-domain reasoning simple for a small team while preserving clean extraction points if measured scale or team topology later justifies services.

```text
Next.js Web      Expo Mobile      Admin/Trust UI
      \               |               /
                  REST /v1
                     |
             FastAPI application
                     |
  +------------------+------------------+
  | identity/profiles/vehicles/trust    |
  | properties/listings/inventory       |
  | geo/search/bookings/payments        |
  | messaging/reviews/utilities         |
  | community/programs/incidents        |
  | notifications                      |
  +------------------+------------------+
                     |
            PostgreSQL + PostGIS
              authoritative state
                     |
             transactional outbox
                     |
               Celery workers
                     |
 Maps | routing | payments | KYC | email/SMS/push

Valkey sits beside the authoritative path for ephemeral cache,
rate limits, queue/broker duties, presence and short-lived coordination.
```

## Core invariants

1. PostgreSQL remains authoritative for users, listings, inventory, bookings, payments, refunds, reviews, messages, verification states, and audit records.
2. Valkey failure must not make an already committed booking/payment cease to exist.
3. Provider-specific structures are translated at adapter boundaries and do not become domain/public API models.
4. One user identity can activate multiple roles.
5. Trust is layered; it is not represented by one global `is_verified` flag.
6. Resource categories use typed extensions rather than one giant nullable listing table.
7. Financially/operationally material side effects are idempotent and auditable.

## Deferred capabilities

Search infrastructure beyond PostGIS, Kubernetes, Kafka, microservices, multiple primary databases, GraphQL, and custom authentication protocols are explicitly deferred until justified by measured requirements.
