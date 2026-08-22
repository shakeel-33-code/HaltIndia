# ADR-0017: Vehicle profiles minimize registration data

## Status

Accepted for Milestone 2.

## Context

Later parking compatibility depends on physical vehicle attributes such as height, width, length and weight. Full registration identifiers are not required for that purpose and would increase privacy and breach impact.

## Decision

Vehicle profiles store compatibility-relevant dimensions plus optional make/model/nickname. Registration data is limited to a two-letter country and a short suffix. Full registration numbers, registration-document images and verification evidence are not stored in this milestone.

Owned vehicle APIs always scope persistence access by authenticated NomadGrid user ID. Cross-user resource lookups return the same not-found response as nonexistent resources.

## Consequences

- The geo/parking compatibility milestone can use authoritative physical dimensions without waiting for vehicle-verification workflows.
- Unnecessary identifying data is excluded from the transactional schema.
- A future vehicle-verification capability must be modeled separately from the vehicle profile rather than adding a generic `is_verified` flag.
