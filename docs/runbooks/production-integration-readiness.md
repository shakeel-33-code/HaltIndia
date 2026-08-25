# Production integration readiness runbook

Use `/production-readiness` or the admin API to record reviewed provider evidence before starting a real field pilot in a production environment.

For each integration class—identity, routing, payments, storage and observability—record the provider name, reviewed state, a non-secret evidence reference and a configuration fingerprint input. The API hashes the fingerprint input before storage. Never paste credentials, API keys, signing secrets, private URLs containing tokens or secret-manager payloads into the evidence record.

Mark an integration `verified` only after an operator has exercised the relevant production path outside this evidence system. Use an expiry when the review must be repeated after a certificate, contract, route-provider licence or configuration rotation.

Capture a readiness snapshot after provider attestations and whenever corridor/policy/critical-incident state changes. A `production_ready=true` snapshot means the technical/provider gate is clear at that moment. It does not mean the market is validated. M17 operational evidence, M19 economics, M28 field evidence and explicit launch/expansion decisions remain separate gates.

If a provider is rotated, create a new attestation. Do not edit the historical record. If verification fails, record a new `failed` attestation with a non-secret incident/evidence reference, remediate, then create a later verified attestation.
