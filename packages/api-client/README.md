# NomadGrid API client

TypeScript client generated from FastAPI's OpenAPI contract. Run `make api-client` after changing public API routes. CI regenerates the contract and fails on drift.

`src/generated/` is generated output and must not be edited manually.

## Milestone 2 surface

The generator now supports the REST shapes used by the identity/profile/vehicle milestone: GET/POST/PATCH/DELETE operations, JSON request bodies, typed success responses, UUID/string path parameters, caller-provided request headers/signals, and 204 responses.

This includes typed methods for user bootstrap/current-user lookup, host-role activation, profile read/update, vehicle list/create/read/update/archive, plus operational/meta endpoints.

Authentication remains provider-neutral. Callers may supply an `Authorization` header through `ApiRequestOptions`; the generated client does not depend on a specific OIDC SDK.

`NomadGridApiError` preserves the HTTP status and parsed safe error body so web/mobile callers can map stable API error codes without treating every non-2xx response as an opaque string.

The generator intentionally fails on unsupported OpenAPI shapes. When the public contract becomes substantially more complex, replace the small in-repo generator with a reviewed permissively licensed OpenAPI generator rather than extending it into an unmaintainable second framework.
