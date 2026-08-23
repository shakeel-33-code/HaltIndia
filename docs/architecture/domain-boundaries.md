# Domain boundaries

Identity/profiles/vehicles were implemented in Milestone 2, properties/listings in Milestone 3, geo/search/compatibility in Milestone 4, inventory/availability/temporary holds in Milestone 5, shared allocations/bookings in Milestone 6, pricing/payments/refunds in Milestone 7, booking-backed reviews/messaging/notifications in Milestone 8, production identity/media/trust/platform hardening in Milestone 9, and typed traveller utilities/road-service freshness in Milestone 10.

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
| search | public discovery orchestration, current-verification/freshness eligibility filtering and deterministic ordering | booking transaction state, authoritative supply ownership |
| route services | typed water/sanitation/mechanic/fuel/emergency POIs, public service-point geodata, provenance, operational/seasonal state, deterministic freshness/confidence and moderated observations | parking allocation truth, arbitrary generic-resource JSON, contributor reputation weighting |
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
              +-- parking listings ---------------+---- parking search / compatibility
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

 contributor -> route services -> moderator review -> public PostGIS service search
                       |
                       +-- typed detail tables
                       +-- provenance / freshness / confidence
                       +-- moderated observations

Domain transactions -- PostgreSQL outbox --> in-app notifications
                                      |
                                      +-- Celery/Valkey delivery coordination

API edge -- platform rate limiting --> Valkey (ephemeral)
       |
       +-- optional privacy-filtered OpenTelemetry/OTLP
```

Properties own canonical physical location and local timezone. Listings own parking-specific description and hard constraints. Trust owns parking approval freshness semantics. Media owns object-processing infrastructure but may call the trust invalidation boundary when a ready/deleted media mutation materially changes a listing. Inventory owns reservable capacity and time-allocation truth. Parking search may read published supply only when the listing's current verification revision is approved; it cannot mutate listing or inventory state. Compatibility reads an authenticated traveller's owned vehicle dimensions and public parking constraints and remains deterministic.

Route services are separate from parking listings because their typed fields, verification cadence and public-location semantics differ. Route-service moderation, operating state, seasonality, freshness and confidence remain independent. A contributor submission or observation is evidence, not authoritative public truth; only moderator/admin acceptance may advance the authoritative projection. Freshness is derived from PostgreSQL timestamps at read time, so correctness does not depend on Celery or Valkey.

Unlike private host-property parking coordinates before booking, approved route-service POIs intentionally expose their service-point coordinates. Reporter/contributor identities, moderation metadata and idempotency keys stay internal. Future private/residential resource types must define their own public projection instead of inheriting the route-service rule.

`inventory_allocations` remains the single PostgreSQL-authoritative occupancy layer for holds and bookings. Payment confirmation preserves the existing allocation. Reviews and messaging read booking relationships but do not own reservation or financial lifecycle.

Messaging participants are derived from the booking traveller and property owner rather than copied into a second membership system. Reviews are derived from completed transaction relationships. Notification delivery is downstream: an unavailable broker/worker may delay delivery but cannot invalidate the originating domain transaction. The same principle applies to media processing: PostgreSQL stores durable processing intent while Celery/Valkey provides scheduling/coordination only.

Production authentication is provider-neutral OIDC/JWKS. NomadGrid verifies identity assertions but retains application authorization locally. Email verification is provider assertion state and is never an account-linking key.

Platform rate limiting and telemetry are cross-cutting infrastructure. They may observe or throttle requests but cannot become authoritative state for bookings, money, verification, messages, media-processing intent or route-service freshness.

## Dependency rules

- Domain modules may depend on stable primitives/interfaces from `shared` but should not import another domain's persistence internals without an explicit application boundary.
- Cross-domain behavior is expressed through explicit application services, public interfaces, or durable domain/outbox events.
- Infrastructure adapters depend inward on ports/interfaces; domain code does not depend on provider SDK classes.
- Authentication and authorization remain distinct: the managed provider establishes identity; NomadGrid evaluates roles, ownership, verification and policy.
- Trust approval is revision-specific. A parking listing cannot be considered publicly approved merely because a historical review case was once approved.
- Media infrastructure owns bytes and processing state; it must not decide listing moderation outcomes beyond invoking the explicit verification-invalidation boundary for material media changes.
- Search/compatibility may read property locations, parking constraints, vehicle dimensions and current verification freshness; they do not own supply or inventory lifecycle.
- Route-service search may read only reviewed route-service state. It must label stale results explicitly and must not reinterpret an expired verification as fresh.
- Route-service observations are append-oriented evidence. Raw community submissions do not directly mutate public service state.
- New third-party POI/data ingestion must pass a separate licensing, attribution, provenance and provider-boundary review before entering the authoritative route-service store.
- Inventory may validate listing/publication ownership and property timezone through explicit queries/interfaces but owns its own units, schedules, exceptions and allocation truth.
- Booking/payment implementations must not replace PostgreSQL allocation integrity with application-only or cache-only locking.
- Reviews may be created only from eligible booking relationships; public review projection must not expose private identity fields.
- Messaging may expose message content only to the booking participants. Message content must not be copied into audit/outbox/notification bodies by default.
- Notifications must not become the source of truth for booking/payment/review/message state. PostgreSQL outbox rows are authoritative notification intent; Celery/Valkey is coordination only.
- Rate limiting may fail open on Valkey outage, but PostgreSQL/domain safety rules must continue to enforce transactional correctness.
- Telemetry must not capture bearer tokens, provider secrets/signatures, private message bodies or exact sensitive supply location/address data.


## Milestone 12 community safety rules

- Community content is constrained to explicit travel jobs; it is not an unbounded engagement feed.
- Direct-message authorization is profile/account based and intentionally separate from booking-chat authorization. Both sides require verified active profiles and either-direction blocking prevents new messages.
- Direct-message bodies remain confidential and must not be copied into notification, audit, telemetry or generic moderation payloads by default.
- Private communities require moderator-managed membership. A private-community identifier alone never grants thread access or membership mutation rights.
- Safety-alert submissions and observations are evidence, not authoritative public truth. Only reviewed approved alerts are public; only accepted observations may alter confidence or effective expiry.
- Public safety-alert search is time-bounded and PostGIS-scoped. Expired alerts are excluded at read time, so correctness does not depend on workers or Valkey.
- Community and safety APIs must not expose exact household stay arrival instructions or weaken the M11 residential-location boundary.


## Journey intelligence

- Trips and provider-derived route snapshots are owned by the `journeys` module; provider geometry is revisioned and expires independently of marketplace resources.
- Routing providers compute routes but do not become the source of truth for parking, stays, utilities, safety alerts, programs, bookings or trust.
- Corridor discovery reads existing domain truth through PostGIS and preserves each domain's publication, verification, freshness and privacy rules.
- Route corrections are evidence until moderation accepts them; a correction never silently mutates provider geometry or public truth.
- Offline trip packs are owner-scoped derived snapshots and must not contain private-message bodies, credentials, payment secrets or unconfirmed residential arrival instructions.


## Pilot readiness

- The `pilot` module owns bounded launch configuration, privacy-minimal funnel evidence and concierge operational cases; it does not own bookings, payments, trust, supply or route truth.
- A pilot event accepts only a constrained event type, anonymous session ID, coarse screen/resource reference, outcome and latency. Arbitrary analytics properties, messages, addresses, email and payment data are outside the contract.
- Pilot cases are authenticated operational evidence. Moderator/admin access is required for case queues and aggregate metrics. Critical issues must be resolved in the authoritative owning domain.
- Anchor supply uses existing host/property/listing APIs and verification states. Pilot tooling never auto-approves or auto-publishes resources.
- Launch geography is runtime configuration and remains disabled until field validation. Browser development identity headers are opt-in non-production tooling, never a production authentication path.


## Live corridor activation

- The `activation` module owns corridor lifecycle, non-secret readiness attestations and derived expansion stage gates. It does not own identity, routing, listings, bookings, payments, storage or trust truth.
- At most one corridor can be active. Activation requires current attestations for identity, routing, payments, storage, anchor supply and operations; the database stores only evidence references, never provider credentials.
- Public pilot events are attributed server-side to the active corridor. Clients cannot choose corridor IDs for telemetry.
- Stage-gate metrics are decision evidence only. Their thresholds cannot auto-publish supply, confirm bookings, approve trust or change payment state.
- OSRM is a replaceable routing adapter. Provider responses remain derived route snapshots; PostgreSQL/PostGIS remains authoritative for NomadGrid-owned journey and corridor state.

## Commercial and financial hardening

- The `commercial` module owns versioned marketplace fee/cancellation/settlement policy, immutable booking commercial snapshots, balanced commercial journals, supplier earnings, payout instructions, settlements, dispute evidence and invoice records. It does not own payment-provider capture truth, booking allocation, listing trust or tax-law interpretation.
- Booking payment orders use the server-owned immutable commercial total. Clients cannot supply payable amounts, fees, tax or supplier earnings.
- `PaymentProvider` remains the acquisition/refund boundary. Supplier settlement is separate; M18 uses a manual-external `PayoutProvider` that creates auditable instructions but cannot assert that money moved.
- Financial journals and entries are append-only and balanced. Refunds and later financial exceptions create compensating records rather than rewriting capture history.
- Supplier payout destinations are opaque external references. Raw bank credentials, card credentials and provider secrets must not enter domain tables, audit metadata, telemetry or outbox payloads.
- Tax basis/rates are versioned configuration only. Jurisdiction-specific tax determination remains a policy/compliance responsibility outside M18.
