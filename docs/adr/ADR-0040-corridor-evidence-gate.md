# ADR-0040: Real-corridor cohort and evidence gate

## Status
Accepted for Milestone 17.

## Context
Milestone 16 made a real corridor explicitly activatable but still left a gap between production-capable software and evidence that a marketplace corridor actually works. Expansion must not be inferred from feature completeness, synthetic traffic or mutable dashboards.

## Decision
NomadGrid will represent controlled pilot participation, evidence snapshots and launch decisions as first-class PostgreSQL records.

Pilot participants are explicitly invited into a corridor cohort, accept participation themselves, may withdraw, and can be marked complete only after becoming active. Cohort state is operational evidence and never grants marketplace trust, booking or payment capability.

Operational support cases are attributed server-side to the active corridor at insert time. Clients cannot choose a corridor identifier for a case.

An evidence snapshot is an append-only materialization of a bounded observation window. It records supply density, corridor-search success, confirmed and cancelled bookings, critical operational cases, participant progress and the exact thresholds applied. A SHA-256 digest covers the normalized metric/threshold/blocker payload so later review can detect accidental or unauthorized recomputation drift.

Launch decisions are also append-only and reference a specific evidence snapshot. `expand` is rejected unless that immutable snapshot passed every configured evidence gate. `continue`, `pause` and `stop` remain available when blockers exist so operators can explicitly record the field decision without falsifying readiness.

PostgreSQL remains authoritative. Evidence snapshots do not mutate booking, payment, trust, listing, routing or participant source records.

## Consequences
NomadGrid can run a real concierge corridor pilot with a traceable cohort and preserve the evidence that supported each decision. Expansion becomes a reviewable decision tied to immutable facts rather than a mutable dashboard state.

This milestone still does not select a real geography, acquire users, create supplier density or prove economics by itself. Those remain field operations inputs; the software only captures and gates the resulting evidence.
