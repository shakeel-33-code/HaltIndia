# ADR-0036: Explicit travel-program commerce responsibilities

- Status: Accepted
- Date: 2026-08-23

## Context

NomadGrid's travel ecosystem adds third-party tour, adventure, expedition, experience and retreat programs after the community layer. The product proposal permits three operating modes: lead-only, affiliate and marketplace booking. Those modes have materially different payment, refund, verification and incident responsibilities; treating NomadGrid as an undefined "middleman" would create unsafe financial and support ambiguity.

Travel operators are also an activated capability on the existing canonical identity, not a second account system. An operator role by itself cannot be treated as current trust evidence because business, licence or insurance evidence may change.

## Decision

1. Travel programs are a separate modular domain from parking/stay `bookable_resources`. They reuse platform identity, PostGIS, audit, outbox and payment-provider primitives without inheriting parking/stay inventory semantics.
2. Every program has one immutable commerce mode:
   - `lead`: payment control and refunds remain with the operator.
   - `affiliate`: payment control and refunds remain with the affiliate partner.
   - `marketplace_booking`: NomadGrid owns the in-platform payment and refund workflow.
3. Commerce responsibility is stored explicitly on the program. Public API clients do not infer responsibility from marketing copy.
4. Operator verification is revision-bound. Approval grants the `operator` capability; editing approved operator evidence invalidates approval, removes the role and pauses published programs until re-review.
5. Program approval is also revision-bound and requires current operator approval. Program edits invalidate the approved revision.
6. Affiliate partner URLs are not exposed in the public program projection. Authenticated referral creation produces an immutable attributed target URL and token, preventing accidental attribution bypass.
7. Lead messages are private handoff content and are excluded from audit and outbox payloads. The operator may read the lead record through the partner authorization boundary.
8. Marketplace departures keep capacity truth in PostgreSQL. Booking creation locks the departure row and counts only active or unexpired reservations before allocating participant capacity.
9. Marketplace bookings snapshot payable amount and cancellation terms. The client never supplies the final payable total.
10. Program checkout uses the existing provider abstraction, signature verification and provider-fetch truth. Captured money that can no longer confirm a booking enters refund handling rather than creating a false confirmation.
11. Program incidents are explicit records for operator non-performance, safety, cancellation, refund, misrepresentation and other cases. Incident descriptions remain outside generic audit payloads.
12. PostgreSQL/PostGIS is authoritative for operator trust, program lifecycle, capacity, attribution, bookings and incidents. Valkey remains ephemeral coordination only.

## Consequences

- Lead and affiliate handoffs do not create fake NomadGrid bookings or imply NomadGrid payment/refund ownership.
- Marketplace-booked programs can use the established provider boundary while retaining program-specific capacity and cancellation rules.
- Operator and program trust cannot survive material evidence/content edits without re-review.
- Partner attribution and program incident escalation are durable and auditable without leaking private handoff or incident text into generic telemetry.
- Milestone acceptance requires deterministic API artifacts, the complete M0-M13 regression suite, `0013 -> 0012 -> 0013` rollback/re-upgrade proof, strict Ruff/mypy checks, and the existing web/Docker smoke gates.
