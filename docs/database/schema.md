# Database schema

PostgreSQL + PostGIS remains NomadGrid's authoritative transactional and geospatial store.

## Schema revisions

Revision `0001` establishes PostGIS. Revision `0002` introduces identity, roles, profiles, vehicles and audit records. Revision `0003` introduces host properties, typed parking listings, listing-media metadata and listing verification review records. Revision `0004` introduces property timezone metadata, inventory units, recurring availability, availability exceptions and temporary holds.

### `users`

Canonical NomadGrid identity. External authentication is represented by the unique pair `(auth_issuer, auth_subject)`; provider payloads are not used as the domain primary key.

### `user_roles`

Many roles may belong to one user. Traveller/host self-activation is application-controlled; privileged roles are not self-service.

### `profiles`

One profile per user containing limited marketplace-facing metadata and onboarding state. It does not contain KYC documents or provider authentication data.

### `vehicles`

Owned vehicle profiles used by compatibility/search domains. Vehicle dimensions have database constraints. Registration storage is deliberately minimized.

### `properties`

Host-controlled physical places. A property owns canonical structured address data, an authoritative PostGIS `geography(Point,4326)` location and an IANA `timezone` used to interpret recurring local availability. A GiST spatial index supports nearby/spatial queries.

### `parking_listings`

Typed parking resources attached to a property. Compatibility constraints are explicit typed columns. Listing lifecycle and verification state are separate constrained fields.

### `listing_media`

Metadata for listing media only; image bytes are not stored in PostgreSQL. Storage keys are server-generated. Registered metadata does not imply a completed or security-scanned object upload.

### `verification_cases`

Append-oriented listing review history, separate from identity/property/vehicle verification.

### `inventory_units`

Reservable capacity owned by one parking listing. A small host may have one unit; a parking facility may have multiple independently reservable units. Status is `active`, `disabled`, or `archived`.

### `availability_rules`

Recurring weekly local-time windows for one inventory unit. `weekday`, `start_local`, and `end_local` are interpreted using the owning property's IANA timezone. Equal start/end denotes an overnight/full-day boundary according to the availability evaluator rather than storing absolute UTC offsets that would become wrong across DST changes.

### `availability_exceptions`

Absolute timezone-aware periods that explicitly open or close inventory regardless of the normal weekly rule. Unavailable exceptions take precedence when they overlap a requested period.

### `inventory_holds`

Short-lived traveller allocations. Each hold stores `starts_at`, `ends_at`, `expires_at`, lifecycle status and a user-scoped idempotency key. `occupied_period` is a stored generated `tstzrange(starts_at, ends_at, '[)')`, giving half-open interval semantics so adjacent reservations do not overlap.

A partial PostgreSQL GiST exclusion constraint on `(inventory_unit_id WITH =, occupied_period WITH &&)` for `status='active'` is the final concurrency guard. This prevents two active overlapping allocations for the same unit from committing even when requests race. `btree_gist` supplies the UUID equality operator needed by that constraint.

Expired holds are transitioned out of `active` state during availability/hold operations before conflict evaluation. A future worker may perform eager cleanup, but worker or Valkey availability is not a correctness dependency.

### `audit_records`

Append-oriented records for meaningful identity/profile/vehicle/property/listing/review/inventory/hold mutations. Audit metadata must not contain credentials, identity documents or private content.

## Ownership and integrity

- `(auth_issuer, auth_subject)` is unique.
- `user_roles` has a composite `(user_id, role)` primary key.
- profiles are one-to-one with users.
- vehicles belong to exactly one user.
- properties belong to one controlling host in the current model.
- parking listings belong to one property.
- inventory units belong to one listing.
- availability rules/exceptions belong to one inventory unit.
- holds belong to one traveller and one inventory unit.
- `(user_id, idempotency_key)` is unique for holds.
- vehicle and parking dimensional constraints are enforced in PostgreSQL as well as API validation.
- property locations use PostGIS and a spatial GiST index.
- overlapping active holds for one inventory unit are rejected by PostgreSQL itself.

Confirmed bookings and payment-ledger tables remain intentionally absent until their milestones define the transaction lifecycle and settlement invariants.
