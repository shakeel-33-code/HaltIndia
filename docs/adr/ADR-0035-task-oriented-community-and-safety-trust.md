# ADR-0035: Task-oriented community and safety trust

- Status: Accepted
- Date: 2026-08-23

## Context

NomadGrid's community layer exists to strengthen travel utility and trust: local verification, route alerts, destination advice, meet-ups and safety reporting. A generic engagement feed would create moderation cost and weak marketplace value. Community features also introduce new privacy and abuse risks that must not weaken the booking, stay-location or messaging boundaries already established.

## Decision

1. Community discussions are scoped to explicit travel jobs (`local_verification`, `route_alert`, `destination_advice`, `meetup`, `safety_discussion`) rather than an unbounded social feed.
2. Communities may be route-, destination-, interest- or trip-scoped. Geographic communities use PostGIS, while non-geographic interest/trip communities may omit a location.
3. Public communities are self-joinable. Private communities require owner/moderator-managed membership. Membership authorization is independent from booking authorization.
4. Direct conversations are a separate authorization model from booking conversations. They require active profiles with a verified provider email assertion and a display name. Blocking either direction prevents new direct messages.
5. Direct-message bodies are private content. Outbox, notification and audit payloads carry identifiers only, never message text.
6. Safety alerts are evidence on submission, not authoritative public truth. New alerts remain `pending` until moderator/admin review. Only approved, non-expired alerts appear in public nearby search.
7. Community confirmations/disputes/resolution observations are append-oriented, reporter-idempotent evidence. They affect alert confidence or expiry only after moderator/admin acceptance.
8. PostgreSQL/PostGIS is authoritative for community membership, messages, reports, moderation and safety-alert state. Valkey may provide cross-cutting request throttling but is not a trust source of truth.
9. Initial abuse controls include bounded text, database-backed per-context creation rates, user blocking, community bans, reports, hide actions and audit records. Attachments, live location sharing, follower graphs and engagement ranking remain out of scope.
10. Milestone acceptance requires the complete M0–M12 regression suite and an explicit `0012 -> 0011 -> 0012` rollback/re-upgrade proof; moderation or privacy gates must not be disabled to obtain green CI.

## Consequences

- Community content remains useful to travel decisions and can be measured by useful route/destination activity instead of raw engagement.
- Safety information cannot become public solely because a user posted it.
- Existing residential stay privacy remains unchanged; community APIs do not expose booking-only arrival instructions or exact private-property data.
- Booking chat and community direct messages can evolve independently because their authorization roots differ.
- Moderation workload is explicit and inspectable through pending alert/report queues rather than hidden inside ranking heuristics.
- Acceptance is gated by deterministic artifacts, strict lint/type checks, migration rollback proof, integration tests and the existing web/Docker smoke suite.
- Any stabilization commit must preserve those gates rather than suppressing or weakening them.
