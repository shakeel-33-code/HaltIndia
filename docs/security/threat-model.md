# Threat model baseline

## Assets

Future high-value assets include identity/profile data, precise location/trip context, property evidence, booking inventory, payment/refund/payout state, private messages, verification decisions, moderation evidence, and privileged admin actions.

## Trust boundaries

```text
Internet clients
  | untrusted input
API boundary
  | authenticated/authorized application calls
Database / Valkey / object storage
  | service credentials
External providers
  | signed/authenticated integrations
Admin/trust operations
  | privileged human actions + audit
```

## Priority threats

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
