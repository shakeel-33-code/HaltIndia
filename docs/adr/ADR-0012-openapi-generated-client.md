# ADR-0012: OpenAPI-generated TypeScript client

Status: Accepted — Milestone 1

FastAPI OpenAPI is the public contract. `scripts/generate_api_client.py` deterministically writes `packages/api-client/openapi.json` and `src/generated/client.ts`. Generated files are committed and CI detects drift. The initial generator intentionally supports the simple M1 schema surface and must fail rather than silently approximate unsupported schemas. A mature permissively licensed generator can replace it when API complexity justifies that dependency.
