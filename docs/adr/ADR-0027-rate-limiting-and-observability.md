# ADR-0027: Ephemeral rate limiting and privacy-safe observability

## Status
Accepted for Milestone 9.

## Context
NomadGrid needs production abuse controls and traceability, but neither rate-limit counters nor telemetry may become authoritative marketplace state or leak high-value credentials/private content.

## Decision
Use Valkey for fixed-minute request counters. Authenticated subjects are keyed by a SHA-256 digest of the Authorization header; anonymous requests use the direct peer IP unless that peer is inside an explicitly configured trusted-proxy CIDR. Rate limiting fails open on Valkey errors and emits a structured degraded-mode warning. Existing PostgreSQL invariants and booking-message abuse controls remain independent.

Introduce OpenTelemetry with opt-in OTLP export and FastAPI/HTTPX/SQLAlchemy instrumentation. Telemetry must not capture bearer tokens, cookies, webhook/payment signatures, private message bodies, exact property addresses or provider/storage credentials.

GitHub Actions and the `uv` CI installer are pinned to immutable/reviewed versions; repository checks reject future mutable remote Action references.

## Consequences
Abuse protection can degrade without corrupting bookings/payments. Operators receive trace context when configured, while local development remains no-op by default. Rate limits are policy controls and may be tuned without schema migrations.
