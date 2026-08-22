# Threat model baseline

## Assets

High-value assets now include external-identity mappings, user role assignments, profile data, vehicle dimensions/registration fragments, host property addresses and coordinates, parking constraints, listing media metadata, verification decisions, reviewer actions, and audit records. Future assets include trip context, booking inventory, payment/refund/payout state, private messages, moderation evidence, and additional privileged admin actions.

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
Property / listing / verification domains
  | host and reviewer policy
PostgreSQL / Valkey / object storage
  | service credentials
External providers
  | signed/authenticated integrations
Admin/trust operations
  | privileged human actions + audit
```

## Implemented identity threats and mitigations

- NomadGrid does not implement a custom password/token protocol; production fails closed until an approved managed-auth adapter is configured.
- Identity is keyed by `(auth_issuer, auth_subject)` so subjects from different issuers cannot collide.
- The fake development authenticator is restricted to local/test/development environments.
- Only traveller and host roles are self-activatable; privileged roles require administrative assignment.
- User-owned resources are queried through the authenticated NomadGrid user ID and cross-user vehicle/property/listing lookups use not-found semantics.
- Full vehicle registration identifiers are not stored.
- Audit records must not contain secrets, tokens, identity documents or private message bodies.

## Milestone 3 supply threats

- IDOR access to another host's property or listing.
- Publishing an unreviewed/rejected listing by manipulating lifecycle endpoints.
- Treating listing approval as universal host/property/KYC verification.
- Forged coordinates or misleading physical compatibility constraints.
- Client-controlled object-storage keys overwriting another user's media.
- Malicious files, MIME spoofing, oversized uploads, EXIF privacy leakage, malware or unsafe imagery.
- Reviewer privilege abuse or unaudited listing decisions.
- Precise private property coordinates leaking before publication.

## Milestone 3 mitigations and boundaries

- Property/listing operations require the host role and are ownership-scoped in SQL; another host receives `PROPERTY_NOT_FOUND` or `LISTING_NOT_FOUND` rather than ownership disclosure.
- Listing publication is a state-machine transition permitted only from approved or paused state; submission atomically moves verification to `pending` and records a pending review case.
- Listing lifecycle and verification state remain separate data fields; approval does not set a global user/property/vehicle verification flag.
- Parking dimensions and coordinate ranges are validated at the API and constrained/indexed in PostgreSQL where appropriate.
- NomadGrid generates media storage keys server-side; clients supply only declared MIME type, size, purpose and ordering metadata.
- The current `registered` media state is metadata-only and is not interpreted as a completed, validated or safe upload.
- Concrete presigned object-storage upload, file-signature validation, malware scanning, EXIF stripping, image validation/compression, moderation and duplicate detection are deliberately not represented as completed until an approved provider/pipeline exists.
- Moderator/admin role checks protect listing review endpoints and decisions are written to verification history and the audit stream.
- Public discovery APIs do not exist yet, so property coordinates are not exposed through a public listing-search surface in this milestone.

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
