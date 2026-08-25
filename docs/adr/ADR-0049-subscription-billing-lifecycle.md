# ADR-0049 — Subscription billing lifecycle without fabricated auto-charge

## Status
Accepted for Milestone 26.

## Context
M22 introduced paid traveller memberships and M23 introduced professional-host organizations, but the payment-provider contract supports provider orders, captured-payment verification and refunds rather than recurring mandates or automatic debits. NomadGrid still needs renewal invoices, grace periods and professional subscription products without claiming a capability the provider boundary does not implement.

## Decision
- Introduce a shared subscription-billing profile for traveller membership renewal and professional-host subscriptions.
- Snapshot price, currency, period length and entitlements into the billing profile; later plan edits do not rewrite an existing subscription contract.
- Generate explicit renewal invoices at period boundaries.
- Invoice payment uses the existing provider order + captured-payment verification flow. Browser callbacks never activate a period by themselves.
- Do not auto-charge. The current provider contract has no mandate/recurring-debit capability.
- Unpaid invoices move a profile to `past_due` with a bounded seven-day grace period, then `expired`.
- Period-end cancellation stops new invoice generation and finalizes after the paid period.
- Traveller billing state propagates to the existing M22 membership subscription; professional-host billing does not create a second ledger or alter marketplace booking economics.
- Subscription lifecycle events are append-only.

## Consequences
NomadGrid gains repeatable subscription renewal, professional plan monetization and entitlement continuity while preserving payment truth. Automatic recurring collection can be added only after a reviewed payment-provider mandate capability exists.

## Deferred
Mandates/autopay, proration, mid-period upgrades/downgrades, automatic refunds, dunning notifications and jurisdiction-specific subscription tax treatment require separate reviewed work.
