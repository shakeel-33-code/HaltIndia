# Local development

Prerequisites: Python 3.13, uv, Node 22, pnpm 11 through Corepack, Docker Compose.

```bash
cp .env.example .env
make doctor
make infra-up
make backend-sync
make migrate
make api-client
make web-install
```

Run API: `cd backend && uv run uvicorn nomadgrid.app:app --reload`.
Run web: `corepack pnpm --filter @nomadgrid/web dev`.

Checks: `make backend-check`, `make web-check`, `make check`.

## Local identity testing

`.env.example` sets `AUTH_MODE=development`. This enables a fake local/test authenticator only when `NOMADGRID_ENV` is `local`, `test`, or `development`. The API refuses to start with development authentication in staging/production-like environments.

Use the fake identity only for local development:

```bash
curl -X POST http://localhost:8000/v1/me/bootstrap \
  -H 'X-Dev-Auth-Subject: local-user-001' \
  -H 'X-Dev-Auth-Email: developer@example.test'

curl http://localhost:8000/v1/me \
  -H 'X-Dev-Auth-Subject: local-user-001' \
  -H 'X-Dev-Auth-Email: developer@example.test'
```

Activate the host role without creating a second account:

```bash
curl -X POST http://localhost:8000/v1/me/roles \
  -H 'Content-Type: application/json' \
  -H 'X-Dev-Auth-Subject: local-user-001' \
  -d '{"role":"host"}'
```

The development headers are not a production authentication protocol. A future managed OIDC adapter will produce the same provider-independent `AuthPrincipal` boundary.

Never use production credentials locally and never enable the development authenticator in staging or production.
