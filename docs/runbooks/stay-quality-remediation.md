# Stay quality remediation runbook

## Trigger

The first traveller review of a completed stay creates one `stay_quality_followups` case. The case is a human-review checkpoint, not an automated suspension based on rating alone.

## Decisions

- `passed`: evidence is consistent with the published quality claim and no remediation is required.
- `remediation_required`: disclosure, hygiene, access, facility or operational issues need host correction before the case can close.
- `resolved`: required remediation has been reviewed and accepted.

For a credible immediate safety concern, use the audited supply pause/verification workflow instead of waiting for ordinary remediation. Do not infer fraud or unsafe conditions from a single low score without reviewing the booking and evidence.

## Privacy

Private booking messages, exact residential arrival details and verification-only media remain separate trust boundaries. This follow-up record stores status/reason references only and must not become a general evidence dump.
