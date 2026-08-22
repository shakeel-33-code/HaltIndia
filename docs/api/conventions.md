# API conventions

No product API is implemented in Milestone 0. These conventions are the contract for Milestone 1 onward.

## Versioning

Public REST endpoints begin under `/v1`.

## Errors

Expected domain errors use stable machine-readable codes plus a safe human-readable message and request/correlation identifier. Production responses never expose stack traces or secrets.

Example shape:

```json
{
  "error": {
    "code": "BOOKING_PERIOD_UNAVAILABLE",
    "message": "The requested period is no longer available.",
    "request_id": "..."
  }
}
```

## Pagination

Growing collections use cursor pagination rather than page-number/offset semantics unless a bounded administrative use case justifies otherwise.

## Idempotency

Dangerous duplicate mutations (especially future booking/payment flows) require idempotency keys with clearly documented scope and retention.

## Models

OpenAPI is the public contract. TypeScript API clients/models are generated from OpenAPI where possible; do not hand-maintain duplicate public API models.

## Providers

Provider-specific payload structures do not appear in public APIs except explicit webhook endpoints that receive provider payloads and translate them at the boundary.
