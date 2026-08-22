# Threat model baseline

## Assets

High-value assets now include the external-identity mapping `(issuer, subject)`, user role assignments, profile data, vehicle dimensions/registration fragments, and audit records. Future assets include precise location/trip context, property evidence, booking inventory, payment/refund/payout state, private messages, verification decisions, moderation evidence, and privileged admin actions.

## Trust boundaries

```text
Managed identity provider
  | authenticated identity assertion
Internet clients
  | untrusted input
API authentication boundary
  | AuthPrincipal
NomadGrid authorization / ownership checks
  | application-owned decisions
PostgreSQL / Valkey / object storage
  | service credentials
External providers
  | signed/authenticated integrations
Admin/trust operations
  | privileged human actions + audit
```

## Milestone 2 identity threats

- Account takeover at the external identity provider.
- Forged or replayed identity assertions.
- Confusing two providers that issue the same `sub`; NomadGrid therefore keys identity by issuer + subject, not subject alone.
- Privilege escalation through self-activating moderator/admin/operator roles.
- Insecure direct-object-reference access to another user's profile or vehicle.
- Development-auth headers accidentally enabled in production.
- Sensitive identity/registration data entering logs or audit metadata.
- Duplicate NomadGrid users created by concurrent first-login/bootstrap requests.

## Milestone 2 mitigations

- No custom password or token protocol is implemented.
- Production defaults to a fail-closed managed-auth boundary until an approved OIDC adapter is configured.
- The fake header authenticator is limited to local/test/development environments and startup fails if it is selected elsewhere.
- External identities are unique on `(auth_issuer, auth_subject)` and bootstrap uses a database conflict boundary so concurrent onboarding cannot create duplicate users.
- A single user has many role assignments; only traveller and host can currently be self-activated. Privileged roles require future administrative policy.
- Vehicle reads/writes are always scoped by authenticated `user_id`; cross-user lookups intentionally return `VEHICLE_NOT_FOUND` to avoid resource-existence leakage.
- Full vehicle registration identifiers are not stored; only country and a short suffix are allowed in this milestone.
- Audit records store action metadata, not secrets, tokens, raw identity documents, or private message bodies.

## Broader priority threats

- Account takeover and authorization bypass.
- Host/traveller impersonation or fraudulent verification evidence.
- Double booking/race conditions.
- Payment webhook forgery/replay and refund/payout abuse.
- SSRF/injection/malicious upload paths.
- Secrets or sensitive data leaked through logs/metrics/errors.
- Abuse/harassment through messaging/community features.
- Stale/incorrect facility or vehicle-compatibility data causing physical safety risk.
- Privileged admin misuse without audit trail.
- Provider outage/timeout causing inconsistent state.

## Baseline mitigations

Managed OIDC authentication, application-owned authorization, input validation, least privilege, durable audit events, database constraints, idempotency, signed webhooks, safe upload architecture, structured/redacted logging, rate limits, provider abstraction, retention rules, backups/restore drills, dependency/container scanning, and incident runbooks.

Each product milestone extends this model before merge when it introduces new assets, entry points, or trust boundaries.
