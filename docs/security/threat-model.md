# Threat model baseline

## Assets

High-value assets now include external-identity mappings, user role assignments, profile data, vehicle dimensions/registration fragments, host property addresses and exact coordinates, parking constraints, listing media metadata, verification decisions, reviewer actions, public-search location projections, and audit records. Future assets include trip context, booking inventory, payment/refund/payout state, private messages, moderation evidence, and additional privileged admin actions.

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
Public geo/search projection
  | published + approved only, privacy reduced
Compatibility engine
  | owned vehicle + public parking constraints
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

## Milestone 3 supply threats and mitigations

- IDOR access to another host's property or listing is mitigated by host-role and SQL ownership scoping with not-found semantics.
- Publication is permitted only from approved or paused lifecycle states; submission atomically moves verification to pending and records a pending review case.
- Listing approval is separate from host/property/vehicle/KYC verification and never becomes a universal `is_verified` flag.
- Parking dimensions and coordinate ranges are validated at the API and constrained/indexed in PostgreSQL where appropriate.
- NomadGrid generates media storage keys server-side; concrete upload scanning, signature validation, EXIF stripping and moderation remain deliberately incomplete.
- Moderator/admin role checks protect review actions, which are recorded in verification history and audit records.

## Milestone 4 geo/search and compatibility threats

- Public discovery accidentally returning draft, rejected, unapproved, paused, or archived supply.
- Exact household street addresses or exact stored coordinates leaking before a booking policy permits disclosure.
- Large/unbounded spatial queries creating database resource exhaustion.
- Invalid or manipulated cursors causing unstable pagination, SQL errors, or information leakage.
- Cross-user access to a traveller's vehicle through compatibility endpoints.
- Treating absent parking clearance data as unlimited capacity and presenting an unsafe vehicle fit as compatible.
- Ranking incompatible supply ahead of safety constraints.
- Spatial-query implementation bypassing the PostGIS index and degrading as supply grows.

## Milestone 4 mitigations and boundaries

- Public search joins active properties only to parking listings whose lifecycle is `published` and verification state is `approved`; non-public listing detail returns not-found semantics.
- Public pre-booking responses omit exact address fields and round coordinates to three decimal places. PostgreSQL retains the exact authoritative point for internal spatial calculations.
- Nearby search validates coordinates, caps radius at 100 km, caps page size at 100 and uses the existing GiST geography index through `ST_DWithin`.
- Bounding-box search validates north/south/east/west ordering, caps page size and uses a PostGIS geography intersection query. Antimeridian-wrapping viewports remain explicitly unsupported in this milestone.
- Search collections use opaque cursors with deterministic ordering. Cursor parsing rejects malformed structures instead of interpolating client-controlled SQL.
- Cursor SQL predicates are emitted only when a cursor is present, avoiding untyped/null prepared-parameter ambiguity and keeping the non-cursor query plan simple.
- Compatibility requests scope the vehicle by both authenticated `user_id` and vehicle ID before any fit result is returned.
- Hard compatibility is deterministic. Any exceeded known constraint yields `incompatible`; missing vehicle or listing data yields `unknown`; only fully known passing constraints yield `compatible`.
- Search does not use ML/LLM ranking for safety eligibility. Publication/verification eligibility and hard physical fit remain explicit gates.
- Integration tests verify the expected GiST index exists; production-scale query-plan/load validation remains a later hardening responsibility.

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
