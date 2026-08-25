# ADR-0052 — Production integration readiness evidence

## Decision

NomadGrid will treat production-provider readiness as explicit, reviewable evidence rather than inferring it from environment variables or successful process startup.

Five integration classes are tracked: identity, routing, payments, storage, and observability. Each attestation stores only provider identity, status, a one-way configuration fingerprint, a non-secret evidence reference, reviewer identity and optional expiry. Secrets are never persisted in readiness evidence.

Immutable readiness snapshots aggregate the latest verified integration evidence with active corridor state, reviewed regional policy, critical operations/safety work and running field-pilot state. A snapshot is evidence of technical production readiness; it is not market validation and does not replace M17 operational evidence, M19 economics, M28 field-pilot proof, or an explicit expansion decision.

## Consequences

- provider verification can expire without rewriting history;
- configuration rotation can be detected by fingerprint change without storing credentials;
- production launch can fail closed on missing reviewed evidence;
- provider attestation remains human-reviewed and non-secret;
- external provider health checks can be added later behind provider-specific adapters without changing the evidence model.
