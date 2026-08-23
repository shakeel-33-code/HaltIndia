# Commercial settlement runbook

## Purpose
Operate M18 supplier earnings and the deliberately manual-external payout boundary without confusing an instruction with proof that funds moved.

## Preconditions
- The booking payment is captured and represented by a balanced commercial capture journal.
- The supplier has an active host role and an opaque payout destination reference.
- An administrator has verified that destination through the organization-approved financial verification process.
- The earning has passed its booking end time plus the commercial policy's settlement hold.
- No operational/legal hold requiring settlement pause exists outside this application.

## Create a settlement
1. Review `/v1/admin/commercial/metrics` and outstanding finance cases.
2. Run `POST /v1/admin/commercial/settlements/run` as an administrator.
3. The database locks eligible earnings with `SKIP LOCKED`, groups them by supplier/currency/destination and creates one `pending_external` payout instruction per group.
4. Read `/v1/admin/commercial/payouts`. Treat the `instruction_reference` as an idempotent operational instruction only; it is not evidence of a bank transfer.
5. Execute the transfer in the reviewed external banking/payment-provider system using the verified destination reference and the exact amount/currency.
6. Reconcile the external receipt/reference against the NomadGrid instruction before confirming.
7. Call `POST /v1/admin/commercial/payouts/{payout_id}/confirm` with the external reference. This marks the associated earnings settled and appends payout journal entries.

## Failure rules
- Never confirm a payout merely because an API instruction exists.
- If the external transfer fails, do not invent an external reference and do not mark the payout paid. Escalate through the finance operations process; automated retry/provider-specific failure state is intentionally deferred.
- If the external system reports an ambiguous timeout, reconcile externally before retrying. Duplicate transfer risk is more important than fast retry.
- A refund or dispute is new financial evidence. Never edit capture, refund, settlement item or invoice records to make balances appear correct.
- Raw bank credentials, API secrets, card data and private payment-provider payloads must not be copied into audit notes, pilot cases or payout destination references.

## Reconciliation checks
For every payout, confirm:
- settlement item sum equals payout amount;
- supplier/currency match the verified finance account;
- all settlement items point to distinct bookings;
- earning state is `settling` before confirmation and `settled` after confirmation;
- payout journal debits supplier payable and credits bank clearing for the same amount;
- no immutable financial record has been altered.

## Tax and invoice boundary
M18 stores versioned tax basis/rates and immutable invoice/credit-note records. It does **not** infer jurisdictional tax law or guarantee a statutory invoice format. Production tax applicability, registration details, numbering rules and document rendering require reviewed regional compliance configuration before public launch.
