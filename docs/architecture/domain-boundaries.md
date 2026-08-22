# Domain boundaries

Identity, profiles and vehicles were implemented in Milestone 2. Milestone 3 implements properties plus the typed parking-listing slice, including listing media metadata and listing verification review. Milestone 4 implements the read-oriented geo/search and deterministic compatibility slice without transferring ownership of supply or vehicle records.

| Domain | Owns | Must not own |
| --- | --- | --- |
| identity | external `(issuer, subject)` mapping, canonical NomadGrid user identity, account status, role activation policy | passwords/token minting, property availability, payment ledger |
| profiles | traveller/host-facing profile data and onboarding state | identity-provider credentials, verification decisions |
| vehicles | user-owned vehicle dimensions/capabilities and privacy-minimized registration metadata | parking inventory, vehicle-verification decisions |
| trust | verification states, evidence references, risk/safety decisions | booking business rules |
| properties | physical property identity/control relationships and canonical owned location | payment settlement, listing lifecycle |
| listings | typed parking resource definitions, compatibility constraints, presentation data, media metadata, listing review state | final payment state, canonical user identity, booking transaction state |
| inventory | availability, quantities, holds, time-slot inventory | raw identity documents |
| geo | provider-neutral spatial primitives and spatial-query semantics over NomadGrid-owned PostGIS data | listing lifecycle, final compliance decision |
| search | public discovery orchestration, cursor contracts, eligibility filtering and deterministic ordering | booking transaction state, authoritative listing/vehicle ownership |
| bookings | reservation lifecycle and cancellation-policy execution | raw card/provider credentials |
| payments | payment intent mapping, ledger, refunds, payouts | listing content |
| messaging | booking/community conversation authorization and metadata | payment ledger |
| reviews | completed-transaction review/reputation events | identity verification |
| utilities | water/sanitation/service-resource domain and freshness | accommodation inventory |
| community | groups/posts/moderation hooks | booking ledger |
| programs | operator travel-program policy/listings | general accommodation inventory |
| notifications | delivery orchestration and provider-neutral messages | domain truth about bookings/payments |
| incidents | safety/support case lifecycle and evidence references | authentication protocol |

## Implemented identity, supply and search boundaries

```text
Managed IdP adapter
      |
 AuthPrincipal
      |
 identity domain ---- user_roles
      |
 canonical user ID
      +------ profiles
      +------ vehicles --------------------+
      +------ properties ---- PostGIS point | 
                    |                       |
                    +------ parking listings|
                                 |          |
                                 +-- media  |
                                 +-- review |
                                            v
                                   search / compatibility
                                   (read-only orchestration)
      |
      +------ audit records
```

Authentication-provider payloads stop at the adapter boundary. Supply domains depend on the stable NomadGrid user ID and explicit host/reviewer policies. Properties own canonical physical location; parking listings reference properties and carry parking-specific constraints instead of duplicating location or becoming a universal nullable resource table.

Milestone 4 search reads published/approved listing state and property geography but does not mutate them. Compatibility reads an authenticated traveller's owned vehicle dimensions and public parking constraints, then returns a deterministic calculation. Missing safety-critical data remains `unknown`; the search domain cannot reinterpret missing limits as unlimited capacity.

Public pre-booking search deliberately exposes less location information than host-owned property APIs: exact street-address fields remain private and coordinates are coarsened. This privacy presentation rule belongs to the public search contract; the authoritative property point remains exact in PostGIS.

Listing lifecycle state and verification evidence remain separate. Listing approval therefore does not imply that the host identity, property control, vehicle, or business has been universally verified.

## Dependency rules

- Domain modules may depend on stable primitives/interfaces from `shared` but should not import another domain's persistence internals.
- Cross-domain behavior is expressed through explicit application services, public interfaces, or domain/outbox events.
- Infrastructure adapters depend inward on ports/interfaces; domain code does not depend on provider SDK classes.
- Circular imports/dependencies are architectural failures, not conveniences to normalize.
- Authentication and authorization remain distinct: the managed provider establishes identity; NomadGrid evaluates roles, ownership, verification and policy.
- Search/compatibility may read property locations, parking constraints and authenticated vehicle dimensions; it must not take ownership of listing lifecycle, property mutation or vehicle records.
- Route-corridor and external-routing concerns remain outside the implemented search boundary until a routing-provider milestone explicitly adds them.
