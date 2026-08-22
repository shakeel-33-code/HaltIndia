# ADR-0016: One identity with multiple roles

## Status

Accepted for Milestone 2.

## Context

A traveller may later become a host, operator, contributor, moderator, or administrator. Separate user rows for each marketplace role would fragment identity, reputation, transaction history, ownership and trust evidence.

## Decision

NomadGrid uses one canonical `users` row per external `(auth_issuer, auth_subject)` and a separate `user_roles` relation. New users receive the traveller role. Traveller and host roles may be self-activated in Milestone 2; privileged roles are not self-service.

## Consequences

- A traveller becoming a host keeps the same NomadGrid user ID.
- Future reputation, verification and transaction records can reference one stable identity while preserving separate domain-specific states.
- Role authorization remains explicit rather than encoded in duplicate account types or a single mutable `user_type` field.
- Privileged role assignment requires future administrative policy and audit controls.
