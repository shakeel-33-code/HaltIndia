# ADR-0018: Properties and typed parking listings

## Status
Accepted for Milestone 3.

## Decision
Properties represent physical host-controlled places and own canonical location/address data. Parking listings are typed sellable/discoverable resources attached to a property. Parking compatibility constraints are explicit columns rather than opaque JSON so later hard compatibility checks can execute before ranking.

Listing lifecycle and verification state are separate concerns. A listing can only be published after administrative approval. Ownership checks return not-found semantics for resources owned by another user to avoid leaking resource existence.

Media bytes are not stored in PostgreSQL. Milestone 3 stores provider-neutral media metadata/storage keys only; presigned object-storage issuance and malware/image processing remain a later provider integration.

## Consequences
- PostGIS remains the authoritative location store and receives a GiST index.
- Vehicle dimensions from Milestone 2 can later be compared deterministically with parking constraints.
- Verification decisions remain auditable and do not collapse into a generic user `is_verified` flag.
