# Domain boundaries

Identity/profiles/vehicles were implemented in Milestone 2, properties/listings in Milestone 3, geo/search/compatibility in Milestone 4, and inventory/availability/temporary holds in Milestone 5.

| Domain | Owns | Must not own |
| --- | --- | --- |
| identity | external `(issuer, subject)` mapping, canonical user identity, account status, role activation policy | passwords/token minting, inventory, payment ledger |
| profiles | traveller/host-facing profile data and onboarding state | provider credentials, verification decisions |
| vehicles | user-owned dimensions/capabilities and privacy-minimized registration metadata | parking inventory, verification decisions |
| trust | verification states, evidence references, risk/safety decisions | booking business rules |
| properties | physical property identity/control, canonical location and local timezone | payment settlement, listing lifecycle |
| listings | typed parking resource definitions, compatibility constraints, presentation/media/review state | allocation truth, final payment state |
| inventory | reservable units, recurring availability, exceptions, temporary holds and allocation conflict invariants | listing content, payment settlement, raw identity documents |
| geo | spatial-query semantics over NomadGrid-owned PostGIS data | listing lifecycle, final compliance decision |
| search | public discovery orchestration, eligibility filtering and deterministic ordering | booking transaction state, authoritative supply ownership |
| bookings | future reservation lifecycle and cancellation-policy execution | raw card/provider credentials |
| payments | future payment intents, ledger, refunds and payouts | listing content |
| messaging | conversation authorization and metadata | payment ledger |
| reviews | completed-transaction reputation events | identity verification |
| notifications | delivery orchestration and provider-neutral messages | domain truth about bookings/payments |
| incidents | safety/support case lifecycle and evidence references | authentication protocol |

## Implemented core boundaries

```text
Managed IdP adapter
      |
 AuthPrincipal
      |
 identity ---- user_roles
      |
      +-- profiles
      +-- vehicles ---------------------------+
      +-- properties -- PostGIS + timezone    |
              |                               |
              +-- parking listings -----------+---- search / compatibility
                      |
                      +-- media / review
                      |
                      +-- inventory units
                              |
                              +-- weekly availability
                              +-- exceptions
                              +-- temporary holds
                                      |
                                      +-- PostgreSQL exclusion constraint
      |
      +-- audit records
```

Properties own canonical physical location and local timezone. Listings own parking-specific description and hard constraints. Inventory owns reservable capacity and time-allocation truth. Search may read published/approved supply but cannot mutate listing or inventory state. Compatibility reads an authenticated traveller's owned vehicle dimensions and public parking constraints and remains deterministic.

Temporary hold overlap protection is an inventory invariant and is enforced in PostgreSQL, not by search, Valkey or a future payment provider. A future booking domain must consume/convert inventory allocations without bypassing that invariant.

Public pre-booking search exposes less location information than host-owned property APIs. Listing approval does not imply universal host/property/vehicle/business verification.

## Dependency rules

- Domain modules may depend on stable primitives/interfaces from `shared` but should not import another domain's persistence internals.
- Cross-domain behavior is expressed through explicit application services, public interfaces, or domain/outbox events.
- Infrastructure adapters depend inward on ports/interfaces; domain code does not depend on provider SDK classes.
- Authentication and authorization remain distinct: the managed provider establishes identity; NomadGrid evaluates roles, ownership, verification and policy.
- Search/compatibility may read property locations, parking constraints and vehicle dimensions; they do not own supply or inventory lifecycle.
- Inventory may validate listing/publication ownership and property timezone through explicit queries/interfaces but owns its own units, schedules, exceptions and holds.
- Booking/payment implementations must not replace PostgreSQL allocation integrity with application-only or cache-only locking.
