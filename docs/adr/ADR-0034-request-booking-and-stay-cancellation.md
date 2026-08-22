# ADR-0034 — Request booking and stay cancellation semantics

Status: accepted

## Context

Accommodation needs both instant booking and host-reviewed request-to-book. Holding a room exclusively for an entire host response window would unnecessarily suppress availability, while cancellation terms must remain stable after purchase.

## Decision

Request bookings use `pending_host` and a `tentative` allocation. Tentative allocations may coexist. Host acceptance attempts to promote one allocation to `active`; the existing PostgreSQL exclusion constraint remains the final arbiter of overlapping active occupancy. Decline/expiry releases the tentative allocation.

Stay policy terms are copied into an immutable booking snapshot. Cancellation quotes are calculated server-side from the captured amount and snapshotted numeric policy. A stay cancellation refund is distinct from a generic goodwill partial refund: once the provider confirms the cancellation refund, the booking is cancelled and its active allocation is released even when the refund is less than the original captured amount.

## Consequences

Host review does not lock scarce inventory for hours, and concurrent accept/instant-book races fail safely in PostgreSQL. Existing bookings cannot be repriced or have cancellation terms silently changed by later host edits.
