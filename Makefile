SHELL := /bin/bash
COMPOSE := docker compose

.PHONY: doctor infra-up infra-status infra-down check ci

doctor:
	python scripts/doctor.py

infra-up:
	$(COMPOSE) up -d --wait

infra-status:
	$(COMPOSE) exec -T postgres pg_isready -U $${POSTGRES_USER:-nomadgrid} -d $${POSTGRES_DB:-nomadgrid}
	$(COMPOSE) exec -T postgres psql -U $${POSTGRES_USER:-nomadgrid} -d $${POSTGRES_DB:-nomadgrid} -tAc "SELECT postgis_version();"
	$(COMPOSE) exec -T valkey valkey-cli ping | grep -q PONG
	@echo "NomadGrid local infrastructure is healthy."

infra-down:
	$(COMPOSE) down

check:
	python scripts/repo_check.py

ci: doctor check infra-up infra-status
	@echo "Milestone 0 CI contract passed."
