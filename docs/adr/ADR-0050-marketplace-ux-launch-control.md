# ADR-0050 — Marketplace UX and launch-control aggregation

## Status
Accepted for Milestone 27.

## Context
NomadGrid's backend now covers marketplace transactions, trust, journeys, community, pilot evidence, economics, regional policy, professional hosts, multi-corridor operations, safety and subscription billing. Operators and users need coherent product surfaces without collapsing fundamentally different evidence states into a single "ready" flag.

## Decision
- Add dedicated web surfaces for traveller membership/billing, professional-host operations, safety, multi-corridor operations and launch control.
- Add a read-only launch aggregation API over existing authoritative domain tables; it owns no booking, payment, policy, trust or evidence truth.
- Launch control explicitly distinguishes `technically_configured` from `field_validated_for_expansion`.
- Technical configuration requires an active corridor with current activation attestations.
- Field validation additionally requires passing operational evidence, passing economic evidence, no open operational/safety blockers and an explicit `expand` decision.
- Public capability metadata lists both implemented product domains and proof that still must come from real field operation.
- Navigation moves from milestone-oriented pilot surfaces toward stable traveller, professional-host, safety, operations and launch destinations.

## Consequences
The product can present the full Scale Platform coherently while continuing to refuse the false inference that feature completion equals market validation. Existing domain APIs remain authoritative; launch readiness is a projection only.

## Deferred
Pixel-complete consumer design, accessibility certification, localization, native mobile applications, analytics experimentation and production identity/provider deployment remain separate release work.
