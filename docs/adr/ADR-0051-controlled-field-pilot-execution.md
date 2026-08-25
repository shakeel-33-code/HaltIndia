# ADR-0051 — Controlled field-pilot execution

## Status
Accepted for Milestone 28.

## Context
M0–M27 provide the product, trust, commercial, evidence, policy, operations, safety, billing and launch-control substrate. The next uncertainty is not another domain feature: it is whether one corridor can produce real supply, real traveller participation and successful supervised transactions. The product proposal explicitly requires corridor selection, interviews, manually onboarded anchor supply, fallback coverage, concierge operation and field evidence before expansion.

## Decision
Add a dedicated `field_pilot` domain that records execution evidence without manufacturing marketplace truth.

A versioned field-pilot plan binds one corridor to one primary resource category, one acquisition persona/channel, explicit zone coverage and measurable minimum targets. Plans are human-approved before they can run, and running requires an active corridor.

Host/traveller interviews are append-only evidence. Supply candidates model the acquisition funnel separately from authoritative listing state; a candidate may only become `linked` when the referenced parking/stay resource is current, verified, published and geographically inside the pilot corridor. Fallback supply is tracked per required zone.

Concierge sessions bind supervised field work to an existing M17 pilot participant and optionally to an existing corridor booking. They never create bookings, payments, reviews, trust badges or economic evidence. A completed session with a booking requires that booking to be confirmed.

Field-pilot readiness is derived from plan thresholds plus authoritative records: interview counts, linked verified supply, per-zone/fallback coverage, active/completed pilot participants and supervised completions/bookings. Completing a field-pilot plan is rejected until those configured targets are met.

## Boundaries
- This domain does not choose the real corridor, persona, acquisition channel or thresholds automatically.
- Evidence references must point to reviewed non-secret field artefacts; raw IDs, credentials and sensitive interview material do not belong in source control or audit metadata.
- Field readiness is not equivalent to M17 operational expansion readiness or M19 economic readiness. Those later evidence gates remain authoritative for expansion.
- No synthetic interview, supply, booking, support-cost or fee evidence is generated.

## Consequences
The repository now contains an auditable bridge between a technically complete platform and a real concierge pilot. Market proof remains a field outcome rather than a software claim.
