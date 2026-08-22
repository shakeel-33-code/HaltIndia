# Threat model baseline

## Assets

High-value assets include external-identity mappings, roles, profile data, vehicle dimensions/registration fragments, host addresses/exact coordinates, parking constraints, listing media metadata, verification decisions, inventory schedules, temporary hold ownership/time ranges/idempotency keys, public-search projections and audit records. Future assets include confirmed bookings, payment/refund/payout state, private messages and incident evidence.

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
Search / compatibility
  | public supply projection + owned vehicle
Inventory / availability / holds
  | host schedule policy + traveller allocation
PostgreSQL
  | authoritative geo + transaction + allocation state
Valkey
  | ephemeral coordination only
External providers
  | signed/authenticated integrations
Admin/trust operations
  | privileged actions + audit
```

## Implemented identity/supply/search controls

- Production identity fails closed until an approved managed-auth adapter exists; development authentication is non-production only.
- Identity is keyed by `(auth_issuer, auth_subject)` and privileged roles are not self-activatable.
- User/host resources use authenticated ownership scoping and not-found semantics across ownership boundaries.
- Listing publication and verification are separate state machines; public search exposes only active-property, published, approved supply.
- Public pre-booking search omits exact address fields and coarsens coordinates.
- Spatial requests are bounded and use PostGIS indexing; malformed cursors fail safely.
- Vehicle compatibility is deterministic and conservative: missing hard-constraint data yields `unknown`, never unlimited capacity.
- Media storage keys are generated server-side; actual upload scanning/EXIF removal/moderation remains a future provider pipeline.

## Milestone 5 inventory and hold threats

- Double allocation caused by concurrent `check available -> insert` requests.
- A host changing inventory or availability belonging to another host.
- A traveller reading/releasing another traveller's hold.
- Retry storms creating duplicate holds after a network timeout.
- Expired holds continuing to block capacity because a worker is down.
- Incorrect timezone handling making a host's local schedule available at the wrong instant.
- Closed/blackout periods being bypassed by the hold endpoint.
- Unbounded hold durations tying up inventory or creating denial-of-service pressure.
- Availability responses leaking who currently holds a resource.

## Milestone 5 mitigations and boundaries

- Inventory belongs to a parking listing and host mutations resolve ownership through the owning property before changing schedules or units.
- Traveller hold reads/releases are scoped by authenticated user ID and return not-found semantics across users.
- PostgreSQL is the final allocation arbiter. `inventory_holds` stores a generated half-open `tstzrange` period and a partial GiST exclusion constraint rejects overlapping `active` holds for the same inventory unit, including under concurrent requests.
- Availability checks are advisory; successful allocation still requires the database constraint to accept the transaction.
- Hold creation requires a user-scoped idempotency key. Reusing a key for different input returns a conflict rather than creating a second allocation.
- Hold duration is bounded and hold start must be in the future.
- Stale `active` holds are transitioned to `expired` before availability/conflict evaluation. Correctness therefore does not depend on Celery, Valkey or a scheduled cleanup process.
- Recurring availability is interpreted with the property's validated IANA timezone; allocation timestamps are timezone-aware absolute instants.
- Explicit unavailable exceptions override normal recurring availability.
- Public availability returns inventory IDs and availability booleans only; it does not disclose the identity of the current holder.
- A 50-way integration race verifies exactly one overlapping active allocation can commit for one inventory/time range.

## Broader priority threats

Account takeover, fraudulent verification evidence, booking-state races, payment webhook forgery/replay, refund/payout abuse, malicious uploads, sensitive logging, abuse through messaging/community features, stale physical compatibility data, privileged admin misuse, and provider outages remain later hardening areas.

## Baseline mitigations

Managed OIDC authentication, application-owned authorization, input validation, least privilege, durable audit events, PostgreSQL constraints, idempotency, signed webhooks, safe upload architecture, structured/redacted logging, bounded queries, provider abstraction, retention rules, backups/restore drills, dependency/container scanning and incident runbooks.

Each milestone extends this model when it introduces new assets, entry points or trust boundaries.
