# ADR-0031 — Thin bookable-resource registry

Status: accepted

## Context

Parking was the first reservable NomadGrid resource, so inventory, booking, pricing, reviews, messaging and media originally reached ownership and domain context through `parking_listings`. Inclusive stays need the same allocation/payment/communication infrastructure without copying that stack or forcing accommodation attributes into parking tables.

## Decision

Introduce `bookable_resources` as a thin integration registry containing only resource identity, type and property ownership context. Parking and stay domain tables remain typed and keep the same UUID as their registry record. Shared inventory references `bookable_resources`; domain-specific attributes remain in `parking_listings` or `stay_listings`.

`inventory_allocations` remains the single PostgreSQL-authoritative occupancy layer. The registry is not a generic JSON marketplace resource and does not own lifecycle, pricing, verification or domain content.

## Consequences

Shared booking infrastructure can resolve property/host/timezone without parking-specific joins. Existing parking identifiers remain stable through deterministic backfill. New bookable domains must still define typed schemas and explicit integration rules rather than adding arbitrary fields to the registry.
