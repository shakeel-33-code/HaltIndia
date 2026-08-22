# ADR-0002: Use Valkey for ephemeral coordination

- Status: Accepted
- Date: 2026-08-22

## Context

The architecture requires a Redis-compatible ephemeral coordination/cache/broker layer, but the project's proprietary-core OSS policy rejects AGPL/GPL/FSL/source-available dependencies without explicit review. Current Redis licensing creates that conflict.

## Decision

Use **Valkey** as the initial Redis-compatible implementation for local/staging/production-oriented architecture.

Valkey may be used for caching, rate limiting, presence, short-lived coordination/locks, Celery broker duties, and idempotency-response caching.

PostgreSQL remains authoritative for booking, payment, verification, audit, and other durable business state.

## Consequences

- Application abstractions should use protocol/client capabilities we actually need rather than vendor-specific administrative features.
- Failure or eviction in Valkey must not erase durable business truth.
- Any future switch back to Redis or another implementation requires license and compatibility review.
