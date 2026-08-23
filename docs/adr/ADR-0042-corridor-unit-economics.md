# ADR-0042 — Corridor unit economics as expansion evidence

## Status

Accepted for Milestone 19.

## Context

NomadGrid already owns server-side booking price snapshots, corridor-scoped commercial policy, payment/refund financial records, supplier earnings and the M17 operational evidence gate. Those records establish transaction truth, but they do not prove that one corridor can operate with sustainable contribution margin.

The product proposal treats marketplace commission as a hypothesis and calls for category-level economics that include payment processing, support, verification, refunds, fraud and acquisition costs. Those costs often originate outside the transaction database and must not be invented or silently inferred.

## Decision

Create a separate corridor economics evidence domain.

1. Field-observed variable costs are stored as immutable, idempotent, evidence-referenced events. Incorrect events are corrected by exact append-only reversals; historical rows are never edited.
2. Booking-scoped cost events must resolve to a booking inside the selected corridor and match the authoritative resource type and, when available, commercial currency.
3. Fee-validation experiments record explicit host/traveller observations. Experiments and observations do not change live commercial policy.
4. Economic snapshots derive booking volume, booking value and realized platform-fee revenue from authoritative booking/commercial/financial records. They combine those figures with corridor cost events and fee observations for a bounded observation window.
5. Each snapshot persists the exact thresholds, blockers, a cost-capture-complete attestation and a SHA-256 digest. Missing reviewed cost capture is itself an expansion blocker.
6. An `expand` launch decision requires both the existing operational evidence snapshot and a passing economic snapshot for the same corridor.

## Metrics

The first gate materializes at least: booking count, gross booking value, gross collected value, realized platform revenue after financial reversals, refunds, payment-processing cost, support cost and minutes, verification cost, host/traveller acquisition cost, refund-handling cost, fraud/chargeback cost, other reviewed variable cost, contribution margin, contribution margin per booking, payment cost in basis points, support minutes per booking, refund rate and fee-observation acceptance.

## Invariants

- Economics is derived evidence, not booking/payment/commercial truth.
- Costs and fee observations must reference non-secret field evidence; credentials and private-message content are forbidden.
- Cost reversal must exactly mirror its original event and may happen once.
- No fee experiment automatically changes traveller or supplier fees.
- A dashboard result never causes geographic expansion by itself; expansion remains an explicit audited launch decision.
- Zero or absent field costs are not treated as complete evidence unless an operator explicitly attests cost capture complete with an evidence reference.

## Consequences

This design makes missing economics visible rather than optimistic, keeps real-world operational inputs distinct from transactional truth, and creates an auditable bridge from a controlled corridor pilot to a later scale decision. It also requires operations to maintain evidence references and periodically review the full variable-cost ledger before snapshots are accepted.