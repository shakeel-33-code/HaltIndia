# ADR-0045: Membership entitlements and traveller retention

## Status
Accepted for Milestone 22.

## Context
NomadGrid's retention strategy extends usefulness across planning, booking, travel, verification and belonging. The commercial proposal places paid membership later in the product sequence for frequent travellers, with offline tools, protection/assistance access, discounts and premium utilities. It also warns against generic engagement mechanics and discounts that destroy contribution margin.

## Decision
Membership is a first-class domain separate from community membership and booking commerce.

- Membership plans are admin-authored, versioned by immutable subscription-time entitlement snapshots, and explicitly activated/retired.
- A traveller may have at most one open membership subscription at a time.
- Membership checkout reuses the configured payment provider's order, capture-verification and signature primitives, but stores membership orders separately from booking payment orders.
- Entitlements are copied from the plan into the subscription when payment is verified. Later plan edits therefore cannot silently rewrite benefits already sold.
- Membership cancellation is period-end cancellation. No prorated refund or recurring auto-charge is fabricated in M22.
- `partner_discount_access` and similar entitlements express eligibility only. They do not mutate booking pricing, commercial snapshots or unit-economics evidence automatically.
- `roadside_partner_access` is partner/service access, not an insurance or emergency-dispatch guarantee.
- Retention artifacts are product-useful, not engagement-feed mechanics: private saved collections, travel journal/expense records, and a lifecycle summary.
- Saved collection items use typed heterogeneous references. No cross-domain ownership is transferred by saving a reference.

## Consequences
This creates a provider-neutral membership foundation while preserving booking/payment invariants and category-level economics. Recurring billing, prorations, insurance/protection contracts, automated discounts, group coordination and price-watch notifications remain separate future work and require explicit product/economic rules.
