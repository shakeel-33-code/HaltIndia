SHELL := /bin/bash
COMPOSE := docker compose

.PHONY: doctor bootstrap infra-up infra-status infra-down backend-sync backend-check migrate migration-check api-client api-client-check web-install web-check web-e2e check release-contract ci release-preflight

doctor:
	python scripts/doctor.py

bootstrap: backend-sync web-install

infra-up:
	$(COMPOSE) up -d --wait postgres valkey

infra-status:
	$(COMPOSE) exec -T postgres pg_isready -U $${POSTGRES_USER:-nomadgrid} -d $${POSTGRES_DB:-nomadgrid}
	$(COMPOSE) exec -T postgres psql -U $${POSTGRES_USER:-nomadgrid} -d $${POSTGRES_DB:-nomadgrid} -tAc "SELECT postgis_version();"
	$(COMPOSE) exec -T valkey valkey-cli ping | grep -q PONG

infra-down:
	$(COMPOSE) down

backend-sync:
	cd backend && uv sync --frozen

backend-check:
	cd backend && uv run ruff format --check . && uv run ruff check . && uv run mypy src && uv run pytest

migrate:
	cd backend && uv run alembic upgrade head

# Current migration head is 0028 and its immediate predecessor is 0027. This is
# intentionally a one-step compatibility proof rather than a historical reset.
migration-check:
	cd backend && uv run alembic downgrade 0027 && uv run alembic upgrade head

api-client:
	cd backend && uv run python ../scripts/generate_api_client.py

api-client-check:
	cd backend && uv run python ../scripts/generate_api_client.py
	git diff --exit-code -- packages/api-client/openapi.json packages/api-client/src/generated/client.ts

web-install:
	corepack pnpm install --frozen-lockfile

web-check:
	corepack pnpm lint && corepack pnpm typecheck && corepack pnpm test && corepack pnpm build

web-e2e:
	corepack pnpm --filter @nomadgrid/web e2e

check:
	python scripts/repo_check.py

release-contract:
	python scripts/release_contract.py

ci: check release-contract backend-check web-check

# Local release gate for periods when hosted CI is unavailable. This intentionally
# requires a real local Postgres/PostGIS + Valkey stack and leaves it running for
# inspection after the checks complete.
release-preflight: doctor check release-contract backend-sync web-install infra-up infra-status migrate migration-check api-client-check backend-check web-check web-e2e
	@echo "NomadGrid local release preflight completed successfully."
