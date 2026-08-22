# ADR-0011: FastAPI runtime structure

Status: Accepted — Milestone 1

## Decision

Keep deployable API wiring in `nomadgrid.app` and cross-cutting infrastructure in `nomadgrid.shared`. Domain modules will be introduced only when their milestones begin. FastAPI routers remain transport adapters; domain logic must not accumulate in route functions.

## Consequences

The API can start small without inventing empty domain abstractions. Future domains receive explicit public interfaces and persistence boundaries while sharing configuration, logging, database and error primitives.
