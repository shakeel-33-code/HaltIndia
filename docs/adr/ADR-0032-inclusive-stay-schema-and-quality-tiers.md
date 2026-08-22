# ADR-0032 — Typed inclusive stays and quality tiers

Status: accepted

## Context

NomadGrid accommodation ranges from household rooms and remote hosts to managed hotels/lodges. Price cannot substitute for minimum safety, hygiene and disclosure requirements, and a generic resource JSON object would make quality and policy rules difficult to validate.

## Decision

Model stays with typed `stay_listings`, quality profiles, policies, pricing, inventory details and bed records. Supported quality tiers are `essential`, `comfort`, `managed` and `remote_host`. Every tier requires secure access, a clean sleeping-area attestation and usable sanitation; higher/specialized tiers add explicit privacy, climate, business-verification or remote-support requirements.

Verification is revision-bound. Material stay/quality/location/media mutations invalidate old approval. Managed-business verification stores decision state and audit references, not raw identity or registration documents.

## Consequences

Public claims are machine-validatable and moderators can explain why a tier qualifies or fails. Adding new stay categories or tiers requires schema/policy review rather than arbitrary JSON extension.
