# Security policy

NomadGrid is security-sensitive because future milestones handle identity, location, bookings, payments, messages, and verification state.

## Reporting

Do not publish suspected vulnerabilities or secrets in public issues. Until a dedicated private disclosure channel is configured, repository owners should triage security findings privately through GitHub's repository security facilities.

## Non-negotiable controls

- No production credentials, tokens, private keys, raw card data, or government-ID documents in Git.
- `.env` is local and ignored; `.env.example` contains safe placeholders only.
- Least privilege and explicit authorization checks are required for protected operations.
- Production authentication will use a managed OIDC-compatible identity provider; NomadGrid owns authorization policy.
- Sensitive evidence is minimized and isolated; provider status/references are preferred over raw identity artifacts.
- Logs must not contain passwords, auth tokens, API secrets, full government identifiers, raw card data, verification documents, or private-message bodies by default.
- Provider webhooks and other financially relevant side effects must be authenticated, idempotent, auditable, and replay-safe.

## Dependency policy

Prefer permissive licenses (MIT/BSD/Apache-2.0). Restrictive/copyleft/source-available dependencies require explicit architectural and legal review before introduction into the proprietary core.

See `docs/security/threat-model.md` and `docs/security/data-classification.md`.
