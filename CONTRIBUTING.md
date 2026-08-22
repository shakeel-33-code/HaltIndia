# Contributing to NomadGrid

## Development model

Meaningful work uses one milestone branch and one reviewable pull request. Do not push unreviewed feature development directly to `main`.

Branch convention: `milestone/<number>-<short-name>` for milestone work and `fix/<short-name>` for scoped fixes.

## Before implementation

For each milestone, inspect current repository state and document architecture, database, migration, security/privacy, provider, UI/UX, test, documentation, rollback, risk, and acceptance impacts. Destructive migrations, major architecture changes, new infrastructure dependencies, and restrictive-license dependencies require explicit approval.

## Quality gate

A PR is not mergeable when an applicable lint, type, test, build, migration, security, or documentation check is known to fail. Never disable tests, remove validation, swallow exceptions, add blanket ignores, or fake provider success to obtain green CI.

## Documentation gate

If a change makes a README, runbook, ADR, API convention, database document, or security document false, update that documentation in the same PR.

## Commit expectations

Keep commits comprehensible and scoped. Do not commit secrets, generated local credentials, production data, or sensitive identity evidence.

## Open-source reuse

Before copying third-party code into the repository, record repository, exact version/commit, license, copied files/patterns, modifications, and notices in `docs/oss-inventory.md`; update `THIRD_PARTY_NOTICES.md` where required.
