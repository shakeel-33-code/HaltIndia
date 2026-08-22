# NomadGrid infrastructure

Milestone 0 contains local Docker Compose infrastructure only. Terraform and AWS deployment definitions begin only when the production-infrastructure milestone is approved.

## Local services

- PostgreSQL 18 + PostGIS 3.6: authoritative future transactional/geospatial store.
- Valkey 9.1.1: ephemeral cache/coordination/broker implementation. It must never become the sole source of truth for bookings or payments.

Run `make infra-up`, `make infra-status`, and `make infra-down` from the repository root.
