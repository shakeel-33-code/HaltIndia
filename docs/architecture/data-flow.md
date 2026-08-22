# Data flow

## Synchronous request

```text
Client
  -> REST /v1 endpoint
  -> authentication context
  -> authorization/policy
  -> application use case
  -> domain validation
  -> SQLAlchemy unit of work
  -> PostgreSQL transaction
  -> response DTO
```

A request ID is generated/propagated at ingress. Correlation IDs are added when work spans requests/jobs/provider calls.

## Asynchronous side effect

```text
Domain transaction
  -> authoritative rows + outbox row committed together
  -> worker reads outbox
  -> idempotent task
  -> provider adapter
  -> result/audit state persisted
```

No job may assume that publishing to Valkey alone durably records a financial or booking state transition.

## Provider boundary

```text
NomadGrid domain type
  -> provider port
  -> adapter translation
  -> external provider
  -> adapter translation
  -> NomadGrid result type
```

Raw Google/Razorpay/KYC/notification-provider payloads are stored only where operational/audit requirements justify it and with explicit security/retention classification.

## Future booking invariant

Availability checks are advisory until protected by the authoritative PostgreSQL transaction/constraint. Redis/Valkey coordination may reduce contention but cannot replace database-enforced overlap protection.
