from __future__ import annotations

from pathlib import Path


def replace(path: str, old: str, new: str) -> None:
    target = Path(path)
    content = target.read_text()
    if old not in content:
        raise SystemExit(f"anchor not found in {path}: {old[:120]!r}")
    target.write_text(content.replace(old, new, 1))


# Keep SQL readable without weakening the repository lint contract.
path = "backend/alembic/versions/0019_commercial_finance.py"
replace(
    path,
    "            traveller_fee_bps integer NOT NULL DEFAULT 0 CHECK (traveller_fee_bps BETWEEN 0 AND 10000),\n"
    "            supplier_fee_bps integer NOT NULL DEFAULT 0 CHECK (supplier_fee_bps BETWEEN 0 AND 10000),\n",
    "            traveller_fee_bps integer NOT NULL DEFAULT 0 CHECK (\n"
    "                traveller_fee_bps BETWEEN 0 AND 10000\n"
    "            ),\n"
    "            supplier_fee_bps integer NOT NULL DEFAULT 0 CHECK (\n"
    "                supplier_fee_bps BETWEEN 0 AND 10000\n"
    "            ),\n",
)
replace(
    path,
    "        ('{BASELINE_PARKING_POLICY_ID}', NULL, 'parking', 1, 'approved', 0, 0, 0, 24, 100, 0, 24, now()),\n",
    "        ('{BASELINE_PARKING_POLICY_ID}', NULL, 'parking', 1, 'approved',\n"
    "         0, 0, 0, 24, 100, 0, 24, now()),\n",
)
replace(
    path,
    "            policy_revision_id uuid NOT NULL REFERENCES commercial_policy_revisions(id) ON DELETE RESTRICT,\n",
    "            policy_revision_id uuid NOT NULL\n"
    "                REFERENCES commercial_policy_revisions(id) ON DELETE RESTRICT,\n",
)
replace(
    path,
    "            payment_transaction_id uuid NOT NULL REFERENCES payment_transactions(id) ON DELETE RESTRICT,\n",
    "            payment_transaction_id uuid NOT NULL\n"
    "                REFERENCES payment_transactions(id) ON DELETE RESTRICT,\n",
)
# The invoice table has the same long policy FK text; replace its remaining occurrence.
replace(
    path,
    "            policy_revision_id uuid NOT NULL REFERENCES commercial_policy_revisions(id) ON DELETE RESTRICT,\n",
    "            policy_revision_id uuid NOT NULL\n"
    "                REFERENCES commercial_policy_revisions(id) ON DELETE RESTRICT,\n",
)

# Split long commercial-router SQL literals.
path = "backend/src/nomadgrid/commercial/router.py"
replace(
    path,
    '            "ON CONFLICT (supplier_user_id) DO UPDATE SET destination_reference=EXCLUDED.destination_reference,"\n',
    '            "ON CONFLICT (supplier_user_id) DO UPDATE SET "\n'
    '            "destination_reference=EXCLUDED.destination_reference,"\n',
)
replace(
    path,
    '            "(id,booking_id,payment_transaction_id,provider_dispute_id,amount_minor,currency,state) "\n'
    '            "VALUES (:id,:booking_id,:payment_transaction_id,:provider_dispute_id,:amount,:currency,:state)"\n',
    '            "(id,booking_id,payment_transaction_id,provider_dispute_id,"\n'
    '            "amount_minor,currency,state) VALUES "\n'
    '            "(:id,:booking_id,:payment_transaction_id,:provider_dispute_id,"\n'
    '            ":amount,:currency,:state)"\n',
)

# Harden settlement accounting and split SQL literals.
path = "backend/src/nomadgrid/commercial/service.py"
replace(
    path,
    '            "UPDATE supplier_earnings SET refunded_minor=LEAST(earned_minor,refunded_minor+:amount),"\n',
    '            "UPDATE supplier_earnings SET "\n'
    '            "refunded_minor=LEAST(earned_minor,refunded_minor+:amount),"\n',
)
replace(
    path,
    '            "ORDER BY e.supplier_user_id,e.currency,e.available_at,e.booking_id FOR UPDATE OF e SKIP LOCKED"\n',
    '            "ORDER BY e.supplier_user_id,e.currency,e.available_at,e.booking_id "\n'
    '            "FOR UPDATE OF e SKIP LOCKED"\n',
)
replace(
    path,
    '                "(id,settlement_run_id,supplier_user_id,currency,amount_minor,status,instruction_reference) "\n'
    '                "VALUES (:id,:run_id,:supplier_user_id,:currency,:amount,\'pending_external\',:reference)"\n',
    '                "(id,settlement_run_id,supplier_user_id,currency,amount_minor,"\n'
    '                "status,instruction_reference) VALUES "\n'
    '                "(:id,:run_id,:supplier_user_id,:currency,:amount,"\n'
    '                "\'pending_external\',:reference)"\n',
)
replace(
    path,
    '                    "(id,settlement_run_id,payout_id,booking_id,supplier_user_id,currency,amount_minor) "\n'
    '                    "VALUES (:id,:run_id,:payout_id,:booking_id,:supplier_user_id,:currency,:amount)"\n',
    '                    "(id,settlement_run_id,payout_id,booking_id,supplier_user_id,"\n'
    '                    "currency,amount_minor) VALUES "\n'
    '                    "(:id,:run_id,:payout_id,:booking_id,:supplier_user_id,"\n'
    '                    ":currency,:amount)"\n',
)
replace(
    path,
    '            "SELECT booking_id,amount_minor,currency,supplier_user_id FROM settlement_items "\n',
    '            "SELECT id,booking_id,amount_minor,currency,supplier_user_id "\n'
    '            "FROM settlement_items "\n',
)
replace(
    path,
    '            reference_type="payout",\n            reference_id=payout_id,\n',
    '            reference_type="settlement_item",\n'
    '            reference_id=cast(UUID, item["id"]),\n',
)

# Once an earning is in settlement/settled state, a traveller refund needs finance review
# rather than racing an external transfer instruction.
path = "backend/src/nomadgrid/payments/router.py"
replace(
    path,
    "    try:\n        provider_refund = await provider.create_refund(\n",
    "    earning_state_result = await session.execute(\n"
    "        text(\n"
    "            \"SELECT state FROM supplier_earnings WHERE booking_id=:booking_id \"\n"
    "            \"FOR UPDATE\"\n"
    "        ),\n"
    "        {\"booking_id\": booking_id},\n"
    "    )\n"
    "    earning_state = earning_state_result.scalar_one_or_none()\n"
    "    if earning_state in {\"settling\", \"settled\"}:\n"
    "        raise ApiError(\n"
    "            status_code=409,\n"
    "            code=\"REFUND_REQUIRES_FINANCE_REVIEW\",\n"
    "            message=(\n"
    "                \"Supplier settlement has started; this refund requires finance review.\"\n"
    "            ),\n"
    "        )\n"
    "    try:\n"
    "        provider_refund = await provider.create_refund(\n",
)

# Split the two test SQL lines flagged by Ruff.
path = "backend/tests/test_m18_integration.py"
replace(
    path,
    '                "SELECT earned_minor,refunded_minor,state FROM supplier_earnings WHERE booking_id=%s",\n',
    '                "SELECT earned_minor,refunded_minor,state FROM supplier_earnings "\n'
    '                "WHERE booking_id=%s",\n',
)
replace(
    path,
    '                    "UPDATE booking_commercial_snapshots SET platform_net_minor=0 WHERE booking_id=%s",\n',
    '                    "UPDATE booking_commercial_snapshots SET platform_net_minor=0 "\n'
    '                    "WHERE booking_id=%s",\n',
)
