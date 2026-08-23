from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import cast
from uuid import UUID, uuid4

from sqlalchemy import text

from nomadgrid.commercial.provider import PayoutProvider, PayoutProviderError
from nomadgrid.identity.dependencies import SessionDep
from nomadgrid.pricing.service import get_or_create_booking_price_snapshot
from nomadgrid.shared.errors import ApiError


@dataclass(frozen=True)
class CommercialSnapshot:
    booking_id: UUID
    policy_revision_id: UUID
    resource_type: str
    supplier_user_id: UUID
    currency: str
    base_amount_minor: int
    traveller_fee_minor: int
    supplier_fee_minor: int
    tax_minor: int
    gross_collected_minor: int
    supplier_net_minor: int
    platform_net_minor: int
    free_cancellation_hours_before: int
    refund_percent_after_cutoff: int
    refund_percent_after_start: int
    settlement_hold_hours: int


def _snapshot(row: Mapping[str, object]) -> CommercialSnapshot:
    mapping = dict(row)
    return CommercialSnapshot(
        booking_id=cast(UUID, mapping["booking_id"]),
        policy_revision_id=cast(UUID, mapping["policy_revision_id"]),
        resource_type=str(mapping["resource_type"]),
        supplier_user_id=cast(UUID, mapping["supplier_user_id"]),
        currency=str(mapping["currency"]),
        base_amount_minor=int(cast(int, mapping["base_amount_minor"])),
        traveller_fee_minor=int(cast(int, mapping["traveller_fee_minor"])),
        supplier_fee_minor=int(cast(int, mapping["supplier_fee_minor"])),
        tax_minor=int(cast(int, mapping["tax_minor"])),
        gross_collected_minor=int(cast(int, mapping["gross_collected_minor"])),
        supplier_net_minor=int(cast(int, mapping["supplier_net_minor"])),
        platform_net_minor=int(cast(int, mapping["platform_net_minor"])),
        free_cancellation_hours_before=int(cast(int, mapping["free_cancellation_hours_before"])),
        refund_percent_after_cutoff=int(cast(int, mapping["refund_percent_after_cutoff"])),
        refund_percent_after_start=int(cast(int, mapping["refund_percent_after_start"])),
        settlement_hold_hours=int(cast(int, mapping["settlement_hold_hours"])),
    )


async def get_or_create_booking_commercial_snapshot(
    session: SessionDep,
    *,
    booking_id: UUID,
    traveller_user_id: UUID,
) -> CommercialSnapshot:
    existing = await session.execute(
        text(
            "SELECT booking_id,policy_revision_id,resource_type,supplier_user_id,currency,"
            "base_amount_minor,traveller_fee_minor,supplier_fee_minor,tax_minor,"
            "gross_collected_minor,supplier_net_minor,platform_net_minor,"
            "free_cancellation_hours_before,refund_percent_after_cutoff,"
            "refund_percent_after_start,settlement_hold_hours "
            "FROM booking_commercial_snapshots WHERE booking_id=:booking_id"
        ),
        {"booking_id": booking_id},
    )
    existing_row = existing.mappings().one_or_none()
    if existing_row is not None:
        return _snapshot(existing_row)

    price = await get_or_create_booking_price_snapshot(
        session,
        booking_id=booking_id,
        traveller_user_id=traveller_user_id,
    )
    context = await session.execute(
        text(
            "SELECT br.resource_type,p.owner_user_id,ST_Y(p.location::geometry)::float8 AS lat,"
            "ST_X(p.location::geometry)::float8 AS lon FROM bookings b "
            "JOIN inventory_allocations a ON a.id=b.allocation_id "
            "JOIN inventory_units i ON i.id=a.inventory_unit_id "
            "JOIN bookable_resources br ON br.id=i.resource_id "
            "JOIN properties p ON p.id=br.property_id "
            "WHERE b.id=:booking_id AND b.traveller_user_id=:user_id"
        ),
        {"booking_id": booking_id, "user_id": traveller_user_id},
    )
    booking = context.mappings().one_or_none()
    if booking is None:
        raise ApiError(status_code=404, code="BOOKING_NOT_FOUND", message="Booking not found.")

    policy = await session.execute(
        text(
            "SELECT cpr.id,cpr.traveller_fee_bps,cpr.supplier_fee_bps,cpr.tax_bps,"
            "cpr.free_cancellation_hours_before,cpr.refund_percent_after_cutoff,"
            "cpr.refund_percent_after_start,cpr.settlement_hold_hours "
            "FROM commercial_policy_revisions cpr "
            "LEFT JOIN pilot_corridors pc ON pc.id=cpr.corridor_id "
            "WHERE cpr.resource_type=:resource_type AND cpr.state='approved' "
            "AND cpr.effective_at<=now() AND (cpr.corridor_id IS NULL OR (pc.state='active' "
            "AND :lat BETWEEN pc.min_latitude AND pc.max_latitude "
            "AND :lon BETWEEN pc.min_longitude AND pc.max_longitude)) "
            "ORDER BY (cpr.corridor_id IS NOT NULL) DESC,cpr.effective_at DESC,cpr.version DESC "
            "LIMIT 1"
        ),
        {
            "resource_type": str(booking["resource_type"]),
            "lat": float(booking["lat"]),
            "lon": float(booking["lon"]),
        },
    )
    selected = policy.mappings().one_or_none()
    if selected is None:
        raise ApiError(
            status_code=409,
            code="COMMERCIAL_POLICY_UNAVAILABLE",
            message="No approved commercial policy applies to this booking.",
        )

    base = price.total_minor
    traveller_fee = base * int(selected["traveller_fee_bps"]) // 10_000
    supplier_fee = base * int(selected["supplier_fee_bps"]) // 10_000
    tax = base * int(selected["tax_bps"]) // 10_000
    gross = base + traveller_fee + tax
    supplier_net = base - supplier_fee
    platform_net = traveller_fee + supplier_fee
    if supplier_net < 0:
        raise ApiError(
            status_code=409,
            code="COMMERCIAL_POLICY_INVALID",
            message="Commercial policy produces a negative supplier earning.",
        )

    cancellation = {
        "free": int(selected["free_cancellation_hours_before"]),
        "after_cutoff": int(selected["refund_percent_after_cutoff"]),
        "after_start": int(selected["refund_percent_after_start"]),
    }
    if str(booking["resource_type"]) == "stay":
        stay_policy = await session.execute(
            text(
                "SELECT free_cancellation_hours_before,refund_percent_after_cutoff,"
                "refund_percent_after_checkin FROM stay_booking_snapshots "
                "WHERE booking_id=:booking_id"
            ),
            {"booking_id": booking_id},
        )
        stay_row = stay_policy.mappings().one_or_none()
        if stay_row is not None:
            cancellation = {
                "free": int(stay_row["free_cancellation_hours_before"]),
                "after_cutoff": int(stay_row["refund_percent_after_cutoff"]),
                "after_start": int(stay_row["refund_percent_after_checkin"]),
            }

    await session.execute(
        text(
            "INSERT INTO booking_commercial_snapshots "
            "(booking_id,policy_revision_id,resource_type,supplier_user_id,currency,"
            "base_amount_minor,traveller_fee_minor,supplier_fee_minor,tax_minor,"
            "gross_collected_minor,supplier_net_minor,platform_net_minor,"
            "free_cancellation_hours_before,refund_percent_after_cutoff,"
            "refund_percent_after_start,settlement_hold_hours) VALUES "
            "(:booking_id,:policy_revision_id,:resource_type,:supplier_user_id,:currency,"
            ":base,:traveller_fee,:supplier_fee,:tax,:gross,:supplier_net,:platform_net,"
            ":free,:after_cutoff,:after_start,:hold_hours)"
        ),
        {
            "booking_id": booking_id,
            "policy_revision_id": selected["id"],
            "resource_type": booking["resource_type"],
            "supplier_user_id": booking["owner_user_id"],
            "currency": price.currency,
            "base": base,
            "traveller_fee": traveller_fee,
            "supplier_fee": supplier_fee,
            "tax": tax,
            "gross": gross,
            "supplier_net": supplier_net,
            "platform_net": platform_net,
            "free": cancellation["free"],
            "after_cutoff": cancellation["after_cutoff"],
            "after_start": cancellation["after_start"],
            "hold_hours": int(selected["settlement_hold_hours"]),
        },
    )
    return CommercialSnapshot(
        booking_id=booking_id,
        policy_revision_id=cast(UUID, selected["id"]),
        resource_type=str(booking["resource_type"]),
        supplier_user_id=cast(UUID, booking["owner_user_id"]),
        currency=price.currency,
        base_amount_minor=base,
        traveller_fee_minor=traveller_fee,
        supplier_fee_minor=supplier_fee,
        tax_minor=tax,
        gross_collected_minor=gross,
        supplier_net_minor=supplier_net,
        platform_net_minor=platform_net,
        free_cancellation_hours_before=cancellation["free"],
        refund_percent_after_cutoff=cancellation["after_cutoff"],
        refund_percent_after_start=cancellation["after_start"],
        settlement_hold_hours=int(selected["settlement_hold_hours"]),
    )


async def _insert_balanced_journal(
    session: SessionDep,
    *,
    booking_id: UUID,
    journal_type: str,
    reference_type: str,
    reference_id: UUID,
    currency: str,
    entries: list[tuple[str, str, int, UUID | None]],
) -> UUID:
    debit = sum(amount for _, direction, amount, _ in entries if direction == "debit")
    credit = sum(amount for _, direction, amount, _ in entries if direction == "credit")
    if debit != credit or debit <= 0:
        raise ApiError(
            status_code=409,
            code="FINANCIAL_JOURNAL_UNBALANCED",
            message="Financial journal would not balance.",
        )
    existing = await session.execute(
        text(
            "SELECT id FROM financial_journals WHERE journal_type=:journal_type "
            "AND reference_type=:reference_type AND reference_id=:reference_id"
        ),
        {
            "journal_type": journal_type,
            "reference_type": reference_type,
            "reference_id": reference_id,
        },
    )
    existing_id = existing.scalar_one_or_none()
    if existing_id is not None:
        return cast(UUID, existing_id)

    journal_id = uuid4()
    await session.execute(
        text(
            "INSERT INTO financial_journals "
            "(id,booking_id,journal_type,reference_type,reference_id,currency) "
            "VALUES (:id,:booking_id,:journal_type,:reference_type,:reference_id,:currency)"
        ),
        {
            "id": journal_id,
            "booking_id": booking_id,
            "journal_type": journal_type,
            "reference_type": reference_type,
            "reference_id": reference_id,
            "currency": currency,
        },
    )
    for account_code, direction, amount_minor, supplier_user_id in entries:
        if amount_minor <= 0:
            continue
        await session.execute(
            text(
                "INSERT INTO financial_entries "
                "(id,journal_id,account_code,direction,amount_minor,supplier_user_id) "
                "VALUES (:id,:journal_id,:account_code,:direction,:amount,:supplier_user_id)"
            ),
            {
                "id": uuid4(),
                "journal_id": journal_id,
                "account_code": account_code,
                "direction": direction,
                "amount": amount_minor,
                "supplier_user_id": supplier_user_id,
            },
        )
    return journal_id


async def record_capture_financials(
    session: SessionDep,
    *,
    booking_id: UUID,
    traveller_user_id: UUID,
    payment_transaction_id: UUID,
) -> None:
    snapshot = await get_or_create_booking_commercial_snapshot(
        session,
        booking_id=booking_id,
        traveller_user_id=traveller_user_id,
    )
    entries: list[tuple[str, str, int, UUID | None]] = [
        ("provider_clearing", "debit", snapshot.gross_collected_minor, None),
        ("supplier_payable", "credit", snapshot.supplier_net_minor, snapshot.supplier_user_id),
        ("platform_fee_revenue", "credit", snapshot.platform_net_minor, None),
        ("tax_liability", "credit", snapshot.tax_minor, None),
    ]
    await _insert_balanced_journal(
        session,
        booking_id=booking_id,
        journal_type="capture",
        reference_type="payment_transaction",
        reference_id=payment_transaction_id,
        currency=snapshot.currency,
        entries=entries,
    )
    if snapshot.supplier_net_minor == 0:
        return
    timing = await session.execute(
        text(
            "SELECT a.ends_at FROM bookings b JOIN inventory_allocations a ON a.id=b.allocation_id "
            "WHERE b.id=:booking_id"
        ),
        {"booking_id": booking_id},
    )
    ends_at = cast(datetime, timing.scalar_one())
    available_at = max(ends_at, datetime.now(UTC)) + timedelta(hours=snapshot.settlement_hold_hours)
    await session.execute(
        text(
            "INSERT INTO supplier_earnings "
            "(booking_id,supplier_user_id,currency,earned_minor,available_at,state) "
            "VALUES (:booking_id,:supplier_user_id,:currency,:earned,:available_at,'pending') "
            "ON CONFLICT (booking_id) DO NOTHING"
        ),
        {
            "booking_id": booking_id,
            "supplier_user_id": snapshot.supplier_user_id,
            "currency": snapshot.currency,
            "earned": snapshot.supplier_net_minor,
            "available_at": available_at,
        },
    )


async def record_refund_financials(
    session: SessionDep,
    *,
    booking_id: UUID,
    refund_id: UUID,
    amount_minor: int,
    traveller_user_id: UUID,
) -> None:
    snapshot = await get_or_create_booking_commercial_snapshot(
        session,
        booking_id=booking_id,
        traveller_user_id=traveller_user_id,
    )
    gross = snapshot.gross_collected_minor
    supplier_reversal = amount_minor * snapshot.supplier_net_minor // gross
    platform_reversal = amount_minor * snapshot.platform_net_minor // gross
    tax_reversal = amount_minor - supplier_reversal - platform_reversal
    entries: list[tuple[str, str, int, UUID | None]] = [
        ("supplier_payable", "debit", supplier_reversal, snapshot.supplier_user_id),
        ("platform_fee_revenue", "debit", platform_reversal, None),
        ("tax_liability", "debit", tax_reversal, None),
        ("provider_clearing", "credit", amount_minor, None),
    ]
    await _insert_balanced_journal(
        session,
        booking_id=booking_id,
        journal_type="refund",
        reference_type="refund",
        reference_id=refund_id,
        currency=snapshot.currency,
        entries=entries,
    )
    if supplier_reversal <= 0:
        return
    await session.execute(
        text(
            "UPDATE supplier_earnings SET "
            "refunded_minor=LEAST(earned_minor,refunded_minor+:amount),"
            "updated_at=now(),state=CASE WHEN refunded_minor+:amount>=earned_minor "
            "THEN 'reversed' ELSE state END WHERE booking_id=:booking_id AND state<>'settled'"
        ),
        {"amount": supplier_reversal, "booking_id": booking_id},
    )


async def refresh_available_earnings(session: SessionDep) -> None:
    await session.execute(
        text(
            "UPDATE supplier_earnings SET state='available',updated_at=now() "
            "WHERE state='pending' AND available_at<=now() AND earned_minor>refunded_minor"
        )
    )


async def create_settlement_run(
    session: SessionDep,
    *,
    admin_user_id: UUID,
    payout_provider: PayoutProvider,
) -> tuple[UUID, int, int]:
    await refresh_available_earnings(session)
    rows = await session.execute(
        text(
            "SELECT e.booking_id,e.supplier_user_id,e.currency,"
            "(e.earned_minor-e.refunded_minor) AS payable_minor,a.destination_reference "
            "FROM supplier_earnings e JOIN supplier_financial_accounts a "
            "ON a.supplier_user_id=e.supplier_user_id AND a.state='verified' "
            "WHERE e.state='available' AND e.earned_minor>e.refunded_minor "
            "ORDER BY e.supplier_user_id,e.currency,e.available_at,e.booking_id "
            "FOR UPDATE OF e SKIP LOCKED"
        )
    )
    candidates = list(rows.mappings().all())
    run_id = uuid4()
    await session.execute(
        text(
            "INSERT INTO settlement_runs (id,state,created_by_user_id) "
            "VALUES (:id,'created',:user_id)"
        ),
        {"id": run_id, "user_id": admin_user_id},
    )
    grouped: dict[tuple[UUID, str, str], list[Mapping[str, object]]] = {}
    for row in candidates:
        key = (
            cast(UUID, row["supplier_user_id"]),
            str(row["currency"]),
            str(row["destination_reference"]),
        )
        grouped.setdefault(key, []).append(row)

    payout_count = 0
    item_count = 0
    for (supplier_user_id, currency, destination_reference), group in grouped.items():
        amount = 0
        for item in group:
            amount += cast(int, item["payable_minor"])
        if amount <= 0:
            continue
        try:
            instruction = await payout_provider.create_instruction(
                supplier_reference=destination_reference,
                amount_minor=amount,
                currency=currency,
                idempotency_key=f"settlement:{run_id}:{supplier_user_id}:{currency}",
            )
        except PayoutProviderError as exc:
            raise ApiError(
                status_code=503,
                code="PAYOUT_PROVIDER_UNAVAILABLE",
                message="Payout instruction could not be created.",
            ) from exc
        payout_id = uuid4()
        await session.execute(
            text(
                "INSERT INTO payouts "
                "(id,settlement_run_id,supplier_user_id,currency,amount_minor,"
                "status,instruction_reference) VALUES "
                "(:id,:run_id,:supplier_user_id,:currency,:amount,"
                "'pending_external',:reference)"
            ),
            {
                "id": payout_id,
                "run_id": run_id,
                "supplier_user_id": supplier_user_id,
                "currency": currency,
                "amount": amount,
                "reference": instruction.reference,
            },
        )
        payout_count += 1
        for item in group:
            await session.execute(
                text(
                    "INSERT INTO settlement_items "
                    "(id,settlement_run_id,payout_id,booking_id,supplier_user_id,"
                    "currency,amount_minor) VALUES "
                    "(:id,:run_id,:payout_id,:booking_id,:supplier_user_id,"
                    ":currency,:amount)"
                ),
                {
                    "id": uuid4(),
                    "run_id": run_id,
                    "payout_id": payout_id,
                    "booking_id": item["booking_id"],
                    "supplier_user_id": supplier_user_id,
                    "currency": currency,
                    "amount": cast(int, item["payable_minor"]),
                },
            )
            await session.execute(
                text(
                    "UPDATE supplier_earnings SET state='settling',updated_at=now() "
                    "WHERE booking_id=:booking_id AND state='available'"
                ),
                {"booking_id": item["booking_id"]},
            )
            item_count += 1
    await session.execute(
        text("UPDATE settlement_runs SET state=:state WHERE id=:id"),
        {"id": run_id, "state": "ready" if payout_count else "completed"},
    )
    return run_id, payout_count, item_count


async def confirm_manual_payout(
    session: SessionDep,
    *,
    payout_id: UUID,
    admin_user_id: UUID,
    external_reference: str,
) -> None:
    result = await session.execute(
        text("SELECT * FROM payouts WHERE id=:id FOR UPDATE"), {"id": payout_id}
    )
    payout = result.mappings().one_or_none()
    if payout is None:
        raise ApiError(status_code=404, code="PAYOUT_NOT_FOUND", message="Payout not found.")
    if payout["status"] == "paid":
        return
    if payout["status"] != "pending_external":
        raise ApiError(
            status_code=409, code="PAYOUT_NOT_CONFIRMABLE", message="Payout cannot be confirmed."
        )
    await session.execute(
        text(
            "UPDATE payouts SET status='paid',external_reference=:external_reference,"
            "confirmed_by_user_id=:admin_user_id,confirmed_at=now() WHERE id=:id"
        ),
        {
            "external_reference": external_reference,
            "admin_user_id": admin_user_id,
            "id": payout_id,
        },
    )
    items = await session.execute(
        text(
            "SELECT id,booking_id,amount_minor,currency,supplier_user_id "
            "FROM settlement_items "
            "WHERE payout_id=:payout_id ORDER BY booking_id"
        ),
        {"payout_id": payout_id},
    )
    for item in items.mappings().all():
        await session.execute(
            text(
                "UPDATE supplier_earnings SET state='settled',updated_at=now() "
                "WHERE booking_id=:booking_id AND state='settling'"
            ),
            {"booking_id": item["booking_id"]},
        )
        await _insert_balanced_journal(
            session,
            booking_id=cast(UUID, item["booking_id"]),
            journal_type="payout",
            reference_type="settlement_item",
            reference_id=cast(UUID, item["id"]),
            currency=str(item["currency"]),
            entries=[
                (
                    "supplier_payable",
                    "debit",
                    cast(int, item["amount_minor"]),
                    cast(UUID, item["supplier_user_id"]),
                ),
                ("bank_clearing", "credit", cast(int, item["amount_minor"]), None),
            ],
        )
    pending = await session.execute(
        text("SELECT COUNT(*) FROM payouts WHERE settlement_run_id=:run_id AND status<>'paid'"),
        {"run_id": payout["settlement_run_id"]},
    )
    if int(pending.scalar_one()) == 0:
        await session.execute(
            text(
                "UPDATE settlement_runs SET state='completed',completed_at=now() WHERE id=:run_id"
            ),
            {"run_id": payout["settlement_run_id"]},
        )
