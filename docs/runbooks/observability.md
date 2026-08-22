# Observability runbook

## Enablement

OpenTelemetry is disabled by default. Set `OTEL_ENABLED=true`, `OTEL_SERVICE_NAME`, and a private `OTEL_EXPORTER_OTLP_ENDPOINT` to export traces through OTLP/HTTP. The API instruments FastAPI, HTTPX and SQLAlchemy boundaries.

## Privacy boundary

Do not configure collectors/instrumentation to capture Authorization headers, cookies, payment/webhook signatures or raw webhook bodies, private booking messages, exact property addresses, or provider/object-storage credentials. Use request IDs, trace IDs, route templates, status codes and safe domain identifiers for correlation.

## Rate-limit degradation

Platform request counters use Valkey. On a Valkey error the request limiter fails open and logs `rate_limit_degraded`; marketplace state remains protected by PostgreSQL constraints and domain authorization. Treat sustained degraded warnings as an operational alert, not as evidence that booking/payment state is corrupt.

## Troubleshooting

If traces are absent, verify `OTEL_ENABLED`, collector endpoint/TLS/network reachability and collector ingestion. If instrumentation increases latency or causes an incident, disable OTel export and restart the API; domain behavior does not depend on telemetry.
