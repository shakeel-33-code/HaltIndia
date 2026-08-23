# Controlled corridor unit-economics runbook

Use this runbook only for a field-selected, controlled corridor. Passing software checks does not substitute for real suppliers, travellers, transactions or operational evidence.

## Before recording economics

- Confirm the corridor is the intended pilot geography and the M16 activation attestations are current.
- Confirm the commercial policy for the resource category is intentional and reviewed.
- Confirm payment, refund and booking reconciliation is healthy before interpreting margin.
- Assign named owners for finance, support, trust/safety, supplier acquisition and traveller acquisition.
- Agree an observation window; use the same window when comparing sequential snapshots.
- Never place processor secrets, bank details, private messages or personal documents in `evidence_ref` or notes.

## Variable-cost capture

Record costs as they are observed. Use the closest supported category: payment processing, support, verification, host acquisition, traveller acquisition, refund handling, fraud, chargeback or other. Use minor currency units. For support, capture both money cost when known and support minutes.

Every cost event requires a durable non-secret evidence reference, for example an internal ticket, reviewed invoice identifier or controlled acquisition ledger reference. Booking-scoped events should be used when the cost can be tied to one transaction; the API rejects a booking outside the corridor or with a mismatched resource type.

Cost events are append-only. If an event is wrong, submit one exact reversal referencing the original event. Never attempt to edit or delete the original record.

## Fee validation

Create a fee experiment with a concrete hypothesis and target persona. Start it explicitly, then record host or traveller observations with the quoted order value and fee basis points. Observations should reflect actual interviews, concierge quotes or approved sequential policy tests. Neutral responses are retained but excluded from the acceptance-rate denominator.

Fee experiments are evidence only. Do not treat an acceptance observation as authorization to change production fees. Live fee changes continue through the versioned commercial-policy workflow.

## Snapshot review

Before marking `cost_capture_complete=true`, review at least these sources for the observation window: processor fees, support time/cost, verification work, host acquisition, traveller acquisition, refund handling, fraud/chargebacks and any other material variable cost. Attach a non-secret review reference.

Create an economic snapshot per resource category and currency. Review:

- booking count and gross booking value;
- realized platform revenue after ledger reversals;
- total variable cost and contribution margin;
- contribution margin per booking;
- payment-processing cost in basis points;
- support minutes per booking;
- refund rate;
- fee-observation coverage and acceptance rate;
- every blocker and the snapshot digest.

Do not edit a snapshot. Correct source truth, record reversals/new evidence as required, then create a new snapshot.

## Expansion decision

An `expand` decision requires two immutable records for the same corridor: a passing operational evidence snapshot from the M17 evidence gate and a passing economic snapshot. If either gate fails, choose `continue`, `pause` or `stop`, correct the underlying field condition, and collect a new observation window.

Expansion is not justified by GMV, listing count or downloads alone. The corridor should demonstrate usable supply, successful searches/bookings, acceptable trust and cancellation outcomes, manageable operations and credible category-level contribution margin.