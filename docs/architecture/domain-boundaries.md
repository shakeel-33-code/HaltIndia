# Domain boundaries

Identity/profiles/vehicles were implemented in Milestone 2, properties/listings in Milestone 3, geo/search/compatibility in Milestone 4, inventory/availability/temporary holds in Milestone 5, shared allocations/bookings in Milestone 6, pricing/payments/refunds in Milestone 7, booking-backed reviews/messaging/notifications in Milestone 8, and production identity/media/trust/platform hardening in Milestone 9.

| Domain | Owns | Must not own |
| --- | --- | --- |
| identity | external `(issuer, subject)` mapping, canonical user identity, verified-contact assertion state, account status, role activation policy | passwords/token minting, inventory, payment ledger |
| profiles | traveller/host-facing profile data and onboarding state | provider credentials, verification decisions |
| vehicles | user-owned dimensions/capabilities and privacy-minimized registration metadata | parking inventory, verification decisions |
| trust | listing verification revisions/cases, evidence references, risk/safety decisions | booking business rules, blanket private-chat access |
| properties | physical property identity/control, canonical location and local timezone | payment settlement, listing lifecycle |
| listings | typed parking resource definitions, compatibility constraints, presentation state and media relationships | allocation truth, final payment state |
| media | private upload quarantine, decode/sanitize/re-encode pipeline, ready media metadata and durable processing intent | listing verification policy, allocation/payment state |
| inventory | reservable units, recurring availability, exceptions, temporary holds and allocation conflict invariants | listing content, payment settlement, raw identity documents |
| geo | spatial-query semantics over NomadGrid-owned PostGIS data | listing lifecycle, final compliance decision |
| search | public discovery orchestration, current-verification eligibility filtering and deterministic ordering | booking transaction state, authoritative supply ownership |
| bookings | durable hold conversion, reservation lifecycle and allocation relationship | raw card/provider credentials, notification delivery truth |
| pricing | current listing rates and immutable booking price snapshots | provider settlement, arbitrary client-supplied payable amounts |
| payments | provider orders, normalized transactions, immutable ledger, refunds and reconciliation | listing content, allocation ownership |
| messaging | booking-scoped participant authorization, conversations, plain-text messages and read state | general direct messaging, payment ledger, moderation incident access |
| reviews | booking-backed transaction reputation and review visibility | identity verification, arbitrary non-transaction reputation |
| notifications | transactional outbox projection, in-app notification/read state and provider-neutral delivery retry state | domain truth about bookings/payments/reviews/messages |
| platform security | production configuration validation, request throttling, trusted-proxy handling and observability boundaries | business-domain truth, payment/booking policy |
| incidents | future safety/support case lifecycle and evidence references | authentication protocol |

## Implemented core boundaries

```text
Managed OIDC IdP
      |
 bearer JWT + JWKS
      |
 AuthPrincipal
      |
 identity ---- user_roles
      |
      +-- profiles
      +-- vehicles -------------------------------+
      +-- properties -- PostGIS + timezone        |
              |                                   |
              +-- parking listings ---------------+---- search / compatibility
                      |
                      +-- verification revisions
                      +-- private media quarantine
                      |       |
                      |       +-- durable media job -> Celery/Valkey -> sanitized ready WebP
                      +-- pricing
                      +-- inventory units
                              |
                              +-- availability / exceptions
                              +-- shared allocations
                                      |
                                      +-- temporary holds
                                      +-- bookings
                                              |
                                              +-- payments / refunds / ledger
                                              +-- booking conversations
                                              +-- transaction reviews

Domain transactions -- PostgreSQL outbox --> in-app notifications
                                      |
                                      +-- Celery/Valkey delivery coordination

API edge -- platform rate limiting --> Valkey (ephemeral)
       |
       +-- optional privacy-filtered OpenTelemetry/OTLP
```

Properties own canonical physical location and local timezone. Listings own parking-specific description and hard constraints. Trust owns approval freshness semantics. Media owns object-processing infrastructure but may call the trust invalidation boundary when a ready/deleted media mutation materially changes a listing. Inventory owns reservable capacity and time-allocation truth. Search may read published supply only when the listing's current verification revision is approved; it cannot mutate listing or inventory state. Compatibility reads an authenticated traveller's owned vehicle dimensions and public parking constraints and remains deterministic.

`inventory_allocations` remains the single PostgreSQL-authoritative occupancy layer for holds and bookings. Payment confirmation preserves the existing allocation. Reviews and messaging read booking relationships but do not own reservation or financial lifecycle.

Messaging participants are derived from the booking traveller and property owner rather than copied into a second membership system. Reviews are derived from completed transaction relationships. Notification delivery is downstream: an unavailable broker/worker may delay delivery but cannot invalidate the originating domain transaction. The same principle applies to media processing: PostgreSQL stores durable processing intent while Celery/Valkey provides scheduling/coordination only.

Production authentication is provider-neutral OIDC/JWKS. NomadGrid verifies identity assertions but retains application authorization locally. Email verification is provider assertion state and is never an account-linking key.

Platform rate limiting and telemetry are cross-cutting infrastructure. They may observe or throttle requests but cannot become authoritative state for bookings, money, verification, messages or media-processing intent.

## Dependency rules

- Domain modules may depend on stable primitives/interfaces from `shared` but should not import another domain's persistence internals without an explicit application boundary.
- Cross-domain behavior is expressed through explicit application services, public interfaces, or durable domain/outbox events.
- Infrastructure adapters depend inward on ports/interfaces; domain code does not depend on provider SDK classes.
- Authentication and authorization remain distinct: the managed provider establishes identity; NomadGrid evaluates roles, ownership, verification and policy.
- Trust approval is revision-specific. A listing cannot be considered publicly approved merely because a historical review case was once approved.
- Media infrastructure owns bytes and processing state; it must not decide listing moderation outcomes beyond invoking the explicit verification-invalidation boundary for material media changes.
- Search/compatibility may read property locations, parking constraints, vehicle dimensions and current verification freshness; they do not own supply or inventory lifecycle.
- Inventory may validate listing/publication ownership and property timezone through explicit queries/interfaces but owns its own units, schedules, exceptions and allocation truth.
- Booking/payment implementations must not replace PostgreSQL allocation integrity with application-only or cache-only locking.
- Reviews may be created only from eligible booking relationships; public review projection must not expose private identity fields.
- Messaging may expose message content only to the booking participants. Message content must not be copied into audit/outbox/notification bodies by default.
- Notifications must not become the source of truth for booking/payment/review/message state. PostgreSQL outbox rows are authoritative notification intent; Celery/Valkey is coordination only.
- Rate limiting may fail open on Valkey outage, but PostgreSQL/domain safety rules must continue to enforce transactional correctness.
- Telemetry must not capture bearer tokens, provider secrets/signatures, private message bodies or exact sensitive supply location/address data.
