# ADR-0005: External providers remain behind NomadGrid interfaces

- Status: Accepted
- Date: 2026-08-22

## Decision

Maps/routing, payments, verification, email, SMS, and push integrations use NomadGrid-owned ports and domain DTOs. Vendor SDK/payload types must not spread into domain entities or public APIs.

## Consequences

- Each provider integration gets a local fake/mock and documented sandbox procedure.
- Provider failures/timeouts are modeled as explicit integration failures and observed with correlation.
- Replacing a vendor should primarily affect its adapter rather than core domain logic.
