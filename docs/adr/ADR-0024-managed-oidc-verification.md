# ADR-0024: Standards-based managed OIDC verification

## Status
Accepted for Milestone 9.

## Context
NomadGrid already owns authorization and canonical user records but deliberately does not implement passwords or a custom token protocol. Production authentication previously failed closed because only the local development authenticator existed.

## Decision
Implement a vendor-neutral `OIDCAuthenticator` that validates bearer JWTs against configured issuer JWKS. Validate signature, issuer, audience, expiry/not-before semantics and an explicit RS256 algorithm allowlist. Cache JWKS briefly and refresh once on an unknown `kid` to support provider key rotation.

Canonical identity remains `(auth_issuer, auth_subject)`. Email is descriptive contact data, never an account-link key. NomadGrid stores/updates an OIDC email only when `email_verified=true`; identities are never automatically linked because two providers assert the same email.

Production configuration must provide an HTTPS JWKS URL, issuer and audience. Development-header authentication remains non-production only.

## Consequences
The application can integrate a managed OIDC provider without vendor SDK coupling. Account linking/recovery remains a separate explicit workflow. JWKS availability is an external authentication dependency and therefore fails closed rather than accepting unverifiable credentials.
