# ADR-0022: Payment provider, ledger and webhook boundary

## Status

Accepted for Milestone 7.

## Context

Milestone 6 deliberately stops bookings at `pending_payment`. Payment confirmation introduces external side effects, retry/replay behavior, money reconciliation, and provider secrets. Browser success callbacks cannot be treated as financial truth, and payment-provider state must not weaken the PostgreSQL inventory-allocation invariant.

## Decision

Use a provider-neutral `PaymentProvider` protocol with a deterministic fake implementation for local/integration tests and a Razorpay Test Mode adapter implemented over the existing `httpx` dependency. NomadGrid does not store card/UPI credentials and does not depend on a provider SDK.

All payable amounts are server-authoritative integer minor units. Hosts configure typed listing pricing (`flat`, `hour`, or `day`); the first payment-order preparation freezes an immutable `booking_price_snapshots` row. The client never supplies the amount used to create a provider order.

A captured payment is a financial fact independent of booking state. Provider order/payment identifiers, normalized transaction state, immutable ledger entries, refund state and webhook-event hashes are stored in PostgreSQL. A booking moves from `pending_payment` to `confirmed` only when a matching captured payment has the expected provider order, amount and currency. The same `inventory_allocations` row remains active; payment confirmation does not release/reacquire capacity.

Webhook verification uses the raw request bytes before JSON parsing. Provider event IDs are deduplicated, and reusing an event ID with a different payload hash is rejected. Events are applied idempotently and must not regress captured financial state. A partial unique index permits at most one captured payment transaction for one payment order.

`payment_ledger_entries` and booking price snapshots are database-immutable through triggers. Refund requests use user-scoped idempotency and provider idempotency. Partial refunds preserve the confirmed booking; a fully processed refund cancels the booking and releases its allocation. More advanced cancellation/refund policy remains a later product-policy concern.

## Consequences

- Browser checkout callbacks alone cannot confirm a booking.
- Provider retries and duplicate webhooks have one financial effect.
- A captured payment is retained in financial evidence even if booking confirmation cannot be applied; reconciliation can then surface the conflict for remediation/refund.
- Pricing changes after snapshot creation cannot change an existing booking's payable amount.
- PostgreSQL remains authoritative for booking, payment and ledger state; Valkey is not a source of financial truth.
- Razorpay-specific transport/authentication details stay behind the provider adapter.
- Production rollback after real payment data exists must use a forward fix or explicit restore/data-preservation procedure rather than destructive downgrade of the Milestone 7 financial tables.
