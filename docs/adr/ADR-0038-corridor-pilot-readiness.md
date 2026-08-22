# ADR-0038 — Corridor pilot readiness is an operational evidence layer

- Status: Accepted
- Date: 2026-08-23

## Context

NomadGrid now has parking, stays, utilities, roadside services, community/safety, programs and route intelligence. The next risk is no longer whether another marketplace domain can be modeled; it is whether a deliberately bounded travel corridor can produce useful search results, trustworthy supply, completed bookings and manageable support economics with real users.

A pilot must not become an alternate source of truth for bookings, payments, trust, route geometry or marketplace resources. It also must not hard-code an unvalidated launch geography into product logic.

## Decision

Milestone 15 adds a thin `pilot` domain for launch configuration, privacy-minimal funnel telemetry and concierge operational cases.

- The launch corridor is environment configuration and is disabled by default. Production refuses to enable a pilot without a complete, valid bounding box and corridor identity.
- `pilot_events` records a constrained event vocabulary, anonymous session UUID, coarse screen/resource references, outcome and latency. It does not accept arbitrary event properties, message text, addresses, email, payment data or free-form user analytics payloads.
- `pilot_cases` records supervised operational failures such as search gaps, supply, booking, trust, safety, routing and freshness issues. Cases are authenticated; review queues and metrics require moderator/admin roles.
- Existing domain APIs remain authoritative. Pilot screens call identity, vehicle, property/listing and journey APIs rather than duplicating those states.
- Anchor supply is submitted into the existing revision-bound verification workflow and is never auto-approved or auto-published by pilot tooling.
- Browser development identity headers are opt-in and non-production only. Production continues to require reviewed OIDC and rejects fake routing/payments or local object storage through the existing production configuration gates.

## Consequences

The pilot can measure search success and surface operational failures without introducing an analytics platform or a second transaction stack. A real corridor can be selected after field validation without code changes. Production launch still requires concrete managed-auth, routing, payment, storage, support and corridor configuration; M15 does not pretend those external decisions are resolved.
