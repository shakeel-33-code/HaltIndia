# ADR-0029: Deterministic route-service freshness and provenance

## Status
Accepted for Milestone 10.

## Context
Traveller utility and road-service information can become dangerous when stale. Moderation approval, current operating state, data freshness and confidence answer different questions and must not be collapsed into one status.

## Decision
Store independent moderation, operational, seasonal, provenance, verification and confidence fields. Every approved resource records `last_verified_at` and a server-calculated `freshness_expires_at`. Category-specific freshness windows are deterministic application policy: water/sanitation 14 days, mechanic 30 days, fuel/emergency 7 days.

Freshness is computed by timestamp comparison at read time; correctness does not depend on Celery or Valkey. Public nearby search defaults to `fresh_only=true`. Callers may explicitly request stale fallback results, which remain labeled `stale` and carry their verification timestamps.

Confidence is a small explainable enum (`low`, `medium`, `high`) plus a reason code. It is derived from reviewed provenance/verification evidence rather than an opaque machine-learning score.

Community confirmations and reports are append-only observations. They do not mutate authoritative route-service state until a moderator/admin accepts them.

## Consequences
A resource can be approved but stale, temporarily closed, or uncertain. This makes the public contract more explicit and prevents old moderation decisions from being misrepresented as current operational truth.
