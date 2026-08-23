# Regional policy and expansion runbook

This runbook operationalises Milestone 20. It is not legal, tax, insurance, or regulatory advice. Jurisdiction-specific requirements must be validated by qualified professionals before a policy pack is approved.

## 1. Define the jurisdiction

Create a jurisdiction with a stable code, country/region metadata, and reviewed geographic bounds. Keep it in `draft` while requirements are being researched. Do not put secrets, raw identity documents, or privileged legal advice in generic evidence references.

Before activation, assign a named legal-change owner and record a non-secret professional-review reference. Activating the jurisdiction means only that NomadGrid has an owned policy boundary; it does not publish supply or activate a corridor.

## 2. Create resource-category policy packs

Create independent versions for `parking`, `stay`, and `travel_program` as needed. Each pack records:

- whether the resource category is supported for launch;
- whether a licence is required and the licence kind;
- the reviewed tax basis-point fact used by downstream commercial controls;
- whether an invoice is required;
- structured operational requirements;
- effective time and professional-review evidence.

Approve only reviewed packs. Approval retires the previously approved version for the same jurisdiction/category. Never edit an approved pack to rewrite history.

## 3. Collect compliance evidence

Where a pack requires a licence or permit, submit resource-scoped compliance evidence and have an administrator review it. Record expiry dates where applicable.

Publication inside an active managed jurisdiction is fail-closed. A resource cannot become published when the current policy is absent, unsupported, or requires a licence that is missing or expired.

## 4. Verify public policy resolution

Use `GET /v1/policy/resolve` with resource type and coordinates. This endpoint exposes operational policy facts only: support status, current version, licence requirement, tax basis points, invoice requirement, structured requirements, and blockers. It intentionally does not expose legal-review references or private evidence.

## 5. Prepare source-corridor evidence

Before expansion, generate and review:

1. an M17 operational evidence snapshot with `expansion_ready=true`;
2. an M19 economic snapshot from the same source corridor with `economics_ready=true`;
3. target-jurisdiction packs for every resource category planned for launch.

Do not fabricate searches, bookings, cost capture, fee observations, supply, licences, or legal review.

## 6. Create and inspect an expansion plan

Create an expansion plan containing the source corridor, target jurisdiction, target corridor bounds, acquisition cohort, required resource categories, immutable M17/M19 evidence IDs, and a non-secret compliance-review reference.

Check `/v1/admin/policy/expansions/{plan_id}/readiness`. Readiness requires:

- target jurisdiction active;
- target corridor fully inside the reviewed jurisdiction;
- passing M17 operational evidence from the source corridor;
- passing M19 economic evidence from the same source corridor;
- one approved, effective, launch-supported pack for every required category.

Resolve every blocker before approval.

## 7. Approve and materialize

Approval records the expansion decision but does not create production inventory. Materialization rechecks readiness and creates a normal `draft` pilot corridor plus all six M16 activation attestations.

The new corridor must still pass identity, routing, payments, storage, anchor-supply, and operations attestations before activation. This preserves the existing production-safety boundary.

## 8. Policy change procedure

When requirements change:

1. create a new draft policy-pack version;
2. obtain qualified review and a fresh evidence reference;
3. update licence requirements, tax facts, invoice requirements, or structured rules in the new version;
4. approve the new version, which retires the previous approved pack;
5. review already-published resources for compliance with the new pack before relying on continued availability;
6. record operational/legal incidents and feed resulting changes into the next reviewed version.

A future automation milestone may add scheduled expiry/reconciliation jobs. Until then, the named legal-change owner remains responsible for initiating this procedure.
