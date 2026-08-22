# ADR-0015: Managed authentication boundary

## Status

Accepted for Milestone 2.

## Context

NomadGrid requires authentication but must not own password storage, token minting, account recovery, MFA, or a custom authentication protocol. The concrete managed OIDC provider is not yet selected.

## Decision

The application owns a provider-independent `Authenticator` interface that resolves an incoming request to an `AuthPrincipal` containing issuer, immutable provider subject, and optional verified profile claims. NomadGrid maps `(issuer, subject)` to its own user ID and owns authorization separately.

Production defaults to a fail-closed authenticator until an approved managed OIDC adapter is configured. A header-based authenticator exists only for local/tests and cannot be selected outside `local`, `test`, or `development` environments.

## Consequences

- Domain entities do not depend on a specific identity vendor's SDK or payload shape.
- Provider replacement does not change NomadGrid user IDs.
- Authorization remains testable without a networked IdP.
- Staging/production cannot accidentally behave as though authentication succeeded when no provider is configured.
- A later milestone/configuration change must choose the concrete provider and implement signature/issuer/audience/expiry verification through this boundary before public deployment.
