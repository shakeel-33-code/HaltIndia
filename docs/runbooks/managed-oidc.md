# Managed OIDC runbook

## Purpose

NomadGrid delegates authentication to a managed OIDC provider and owns authorization internally. Do not add passwords, password reset flows, custom access-token signing, or email-based implicit account linking to the application.

## Required production configuration

Set `AUTH_MODE=oidc`, `OIDC_ISSUER`, `OIDC_AUDIENCE`, and an HTTPS `OIDC_JWKS_URL`. The reviewed algorithm allowlist is `RS256`. Production startup rejects missing/insecure combinations.

The provider must issue bearer JWTs whose `iss`, `aud`, `sub`, and `exp` claims match configuration. A verified email may be supplied as `email` plus `email_verified=true`; NomadGrid discards unverified email claims.

## Rotation and outage behavior

JWKS is cached for a bounded interval. An unknown token `kid` causes one immediate JWKS refresh before authentication is rejected. If JWKS cannot be obtained when a key is required, authentication fails closed with `AUTH_PROVIDER_UNAVAILABLE`; existing database state remains untouched.

## Incident checks

For widespread 401s, confirm issuer/audience configuration and provider token claims. For `AUTH_PROVIDER_UNAVAILABLE`, check JWKS network/TLS reachability. Never log or paste production JWTs into tickets. Correlate by request/trace IDs and provider key ID only.
