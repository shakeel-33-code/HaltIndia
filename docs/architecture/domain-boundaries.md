# Domain boundaries

Identity, profiles and vehicles are implemented in Milestone 2. Other rows below remain target ownership boundaries whose directories/schema appear only when their milestone begins.

| Domain | Owns | Must not own |
| --- | --- | --- |
| identity | external `(issuer, subject)` mapping, canonical NomadGrid user identity, account status, role activation policy | passwords/token minting, property availability, payment ledger |
| profiles | traveller/host-facing profile data and onboarding state | identity-provider credentials, verification decisions |
| vehicles | user-owned vehicle dimensions/capabilities and privacy-minimized registration metadata | parking inventory, vehicle-verification decisions |
| trust | verification states, evidence references, risk/safety decisions | booking business rules |
| properties | physical property identity/control relationships | payment settlement |
| listings | typed resource definitions, presentation attributes, media references | final payment state |
| inventory | availability, quantities, holds, time-slot inventory | raw identity documents |
| geo | owned spatial data, spatial primitives, provider-neutral route/location types | final compliance decision |
| search | query/ranking orchestration after hard constraints | booking transaction state |
| bookings | reservation lifecycle and cancellation-policy execution | raw card/provider credentials |
| payments | payment intent mapping, ledger, refunds, payouts | listing content |
| messaging | booking/community conversation authorization and metadata | payment ledger |
| reviews | completed-transaction review/reputation events | identity verification |
| utilities | water/sanitation/service-resource domain and freshness | accommodation inventory |
| community | groups/posts/moderation hooks | booking ledger |
| programs | operator travel-program policy/listings | general accommodation inventory |
| notifications | delivery orchestration and provider-neutral messages | domain truth about bookings/payments |
| incidents | safety/support case lifecycle and evidence references | authentication protocol |

## Milestone 2 identity boundary

```text
Managed IdP adapter
      |
 AuthPrincipal
      |
 identity domain ---- user_roles
      |
 canonical user ID
      +------ profiles
      +------ vehicles
      +------ audit records
```

Authentication provider payloads stop at the adapter boundary. Other domains depend on the stable NomadGrid user ID and explicit role/ownership policy, not provider-specific subject strings.

## Dependency rules

- Domain modules may depend on stable primitives/interfaces from `shared` but should not import another domain's persistence internals.
- Cross-domain behavior is expressed through explicit application services, public interfaces, or domain/outbox events.
- Infrastructure adapters depend inward on ports/interfaces; domain code does not depend on provider SDK classes.
- Circular imports/dependencies are architectural failures, not conveniences to normalize.
- Authentication and authorization remain distinct: the managed provider establishes identity; NomadGrid evaluates roles, ownership, verification and future policy.
