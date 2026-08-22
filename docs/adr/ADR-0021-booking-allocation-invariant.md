# ADR-0021: Booking allocation invariant

## Status
Accepted for Milestone 6.

## Context
Milestone 5 protected temporary holds with a PostgreSQL exclusion constraint. A durable booking must continue protecting the same physical inventory period during hold conversion; releasing a hold and inserting a booking in separate allocation domains would create a race window.

## Decision
Use `inventory_allocations` as the single database-authoritative occupancy layer for both temporary holds and bookings. Active allocations use a generated half-open `tstzrange` and a partial GiST exclusion constraint on `(inventory_unit_id WITH =, occupied_period WITH &&)`.

Existing Milestone 5 holds are backfilled one-to-one into allocations in revision `0005`. New hold inserts are synchronized into the allocation layer by a database trigger so the existing hold API cannot bypass the invariant. Hold-to-booking conversion keeps the same allocation active and changes its semantic kind rather than releasing and recreating occupancy.

Bookings begin in `pending_payment`; Milestone 6 deliberately does not represent them as payment-confirmed. Cancellation or pending-payment expiry releases the shared allocation. Expiry correctness is evaluated from PostgreSQL timestamps and does not depend on Valkey or a worker. Payment-provider behavior and the eventual paid/confirmed transition remain a later milestone.

Vehicle compatibility is re-evaluated at booking creation. `incompatible` blocks conversion. `unknown` requires explicit traveller acknowledgement; it is never silently treated as compatible.

## Consequences
- Holds and bookings cannot overlap for the same inventory even under concurrent requests.
- Hold-to-booking conversion has no availability gap.
- Payment integration can later transition booking state without redesigning inventory occupancy.
- The `0005` downgrade is destructive for booking records and is suitable only before real booking data exists unless a data-preservation plan is executed.
