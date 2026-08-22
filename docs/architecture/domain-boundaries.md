# Domain boundaries

These are target ownership boundaries. Directories are created when their milestone begins; this document does not claim those modules are implemented.

| Domain | Owns | Must not own |
| --- | --- | --- |
| identity | external identity mapping, account identity, role activation | property availability, payment ledger |
| profiles | traveller/host-facing profile data | verification decisions |
| vehicles | vehicle dimensions/capabilities/evidence references | parking inventory |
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

## Dependency rules

- Domain modules may depend on stable primitives/interfaces from `shared` but should not import another domain's persistence internals.
- Cross-domain behavior is expressed through explicit application services, public interfaces, or domain/outbox events.
- Infrastructure adapters depend inward on ports/interfaces; domain code does not depend on provider SDK classes.
- Circular imports/dependencies are architectural failures, not conveniences to normalize.
