# ADR-0041: Commercial and financial hardening

## Status
Accepted for Milestone 18.

## Context
NomadGrid already records server-authoritative booking prices, provider payment orders, captured payment truth, refunds and an immutable payment-event ledger. That foundation does not answer the complete marketplace questions required for a live corridor: which commercial policy applied, how fees and tax were calculated, what the supplier earned, when earnings become payable, which settlement consumed them, and whether an external payout was actually confirmed.

The product proposal treats marketplace commission as an assumption to validate, not a constant to hard-code. Tax applicability and rates are also jurisdictional policy decisions rather than facts the application may infer on its own.

## Decision

1. Commercial policies are explicit, versioned records scoped globally or to a corridor and resource type. A booking freezes one immutable commercial snapshot before a provider payment order is created.
2. Client-supplied money is never authoritative. Integer minor units are used throughout.
3. Payment-provider acquisition/refund truth remains in the existing payments domain. Commercial accounting is a downstream projection that cannot rewrite capture/refund history.
4. Commercial journals are double-entry, balanced before insertion and append-only at the database boundary.
5. Supplier earnings are derived once per booking from the frozen snapshot. Refunds create compensating journals and reduce unsettled earnings rather than rewriting the capture journal.
6. Payout acquisition is a separate provider boundary from traveller payments. M18 deliberately uses a `manual_external` payout adapter: it creates an auditable transfer instruction but cannot assert that funds moved. An administrator records the reviewed external transfer reference to confirm settlement.
7. Supplier payout destinations are opaque provider/banking references. NomadGrid does not store raw bank credentials in the marketplace domain.
8. Invoice records are immutable evidence tied to the commercial policy revision. M18 provides an invoice/credit-note record foundation; jurisdiction-specific tax determination and statutory document generation remain separate compliance work.
9. Disputes are explicit financial evidence. Provider-specific automated dispute ingestion and legal evidence workflows are deferred until a production payout/payment provider is selected and reviewed.

## Consequences

- Historical bookings remain reproducible even after fee policies change.
- A five-percent commission, GST rate or settlement delay is never embedded as product truth.
- Finance can reconcile supplier earnings and payout instructions back to individual bookings.
- Manual payout confirmation is intentionally conservative: the repository cannot fabricate a successful bank transfer.
- Future automated payout providers can implement the payout port without coupling booking/payment code to a vendor SDK.

## Rejected alternatives

- A single `COMMISSION_PERCENT` environment variable: not revisioned, not category/corridor aware and not reproducible historically.
- Mutating payment ledger rows during refunds or disputes: destroys provider/audit history.
- Extending `PaymentProvider` to own supplier payouts: unnecessarily couples acquiring and settlement vendors.
- Storing bank account credentials directly: expands sensitive-data scope without being required by the marketplace domain.
