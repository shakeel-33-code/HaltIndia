# Database schema

PostgreSQL + PostGIS remains NomadGrid's authoritative transactional and geospatial store.

## Milestone 2 schema

Revision `0001` establishes PostGIS. Revision `0002` introduces the first product-domain tables.

### `users`

Canonical NomadGrid identity. External authentication is represented by the unique pair `(auth_issuer, auth_subject)`; provider payloads are not used as the domain primary key. User status is constrained to `active`, `suspended`, or `deleted`.

### `user_roles`

Many roles may belong to one user. Current role values are traveller, host, operator, contributor, moderator, and admin. Traveller/host self-activation policy is application-controlled; privileged roles are not self-service.

### `profiles`

One profile per user. Contains limited marketplace-facing metadata and onboarding state. It does not contain KYC documents or provider authentication data.

### `vehicles`

Owned vehicle profiles used by later compatibility/search domains. Vehicle dimensions have database constraints. Vehicle records are soft-archived rather than normally deleted. Registration storage is deliberately minimized to country plus a short suffix; full registration identifiers are not part of this milestone.

### `audit_records`

Append-oriented records for meaningful identity/profile/vehicle mutations. Records contain actor/subject identifiers, action, target metadata and non-sensitive JSON metadata. Audit metadata must not become a dumping ground for credentials, identity documents or private content.

## Ownership and integrity

- `(auth_issuer, auth_subject)` is unique.
- `user_roles` has a composite `(user_id, role)` primary key.
- profiles are one-to-one with users.
- vehicles belong to exactly one user.
- foreign keys enforce domain ownership relationships.
- dimensional vehicle constraints are enforced in PostgreSQL as well as API validation.

Properties, listings, inventory, bookings and payments are still intentionally absent; their schemas arrive only when their milestones establish domain invariants and concurrency rules.
