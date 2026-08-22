# ADR-0001: Repository and product naming

- Status: Accepted
- Date: 2026-08-22

## Context

The available GitHub repository is named `HaltIndia`, while the approved product/business and engineering documents consistently name the product `NomadGrid`.

## Decision

Use `shakeel-33-code/HaltIndia` as the repository. Preserve **NomadGrid** as the product name and application/code namespace (`nomadgrid`).

## Consequences

- Repository URLs retain `HaltIndia`.
- Package/module names, docs, UI copy, service names, and architecture use `NomadGrid` unless a future explicit rebrand ADR supersedes this decision.
- No silent rename of the product occurs due only to repository naming.
