# ADR-0003: Modular monolith first

- Status: Accepted
- Date: 2026-08-22

## Decision

Build one Python/FastAPI backend deployment boundary initially, with explicit domain modules and provider ports. Do not introduce microservices, Kafka, Kubernetes, GraphQL, or multiple primary databases without measured need and a new ADR.

## Rationale

NomadGrid has broad product scope and strong transactional coupling across identity, inventory, booking, payment, trust, and geospatial workflows. A modular monolith gives a small team simpler transactions, observability, deployment, debugging, and refactoring while domain boundaries preserve future extraction options.

## Extraction triggers

A service split should be considered only when supported by evidence such as independently scaling workload, materially different availability/security boundary, team ownership pressure, deployment cadence conflict, or unacceptable coupling that cannot be resolved within the module architecture.
