from __future__ import annotations

from datetime import UTC, datetime
from typing import cast
from uuid import UUID, uuid4

from sqlalchemy import text

from nomadgrid.commercial.service import record_capture_financials, record_refund_financials
from nomadgrid.identity.dependencies import SessionDep
from nomadgrid.payments.provider import (
    PaymentProvider,
    PaymentProviderError,
    ProviderPayment,
    ProviderRefund,
    ProviderWebhookEvent,
)
from nomadgrid.shared.audit import append_audit_record
from nomadgrid.shared.errors import ApiError


def provider_error(exc: PaymentProviderError) -> ApiError:
    del exc
    return ApiError(
        status_code=503,
        code="PAYMENT_PROVIDER_UNAVAILABLE",
        message="Payment provider is temporarily unavailable.",
    )


async def expire_booking_if_due(
    session: SessionDep, *, booking_id: UUID, traveller_user_id: UUID
) -> None:
    result = await session.execute(
        text(
            "SELECT id, allocation_id, status, expires_at FROM bookings "
            "WHERE id=:booking_id AND traveller_user_id=:user_id FOR UPDATE"
        ),
        {"booking_id": booking_id, "user_id": traveller_user_id},
    )
    booking = result.mappings().one_or_none()
    if booking is None:
        raise ApiError(status_code=404, code="BOOKING_NOT_FOUND", message="Booking not found.")
    if booking["status"] == "pending_payment" and booking["expires_at"] <= datetime.now(UTC):
        await session.execute(
            text("UPDATE bookings SET status='expired', updated_at=now() WHERE id=:id"),
            {"id": booking_id},
        )
        await session.execute(
            text("UPDATE inventory_allocations SET state='released' WHERE id=:id"),
            {"id": booking["allocation_id"]},
        )
        await append_audit_record(
            session,
            actor_user_id=None,
            subject_user_id=traveller_user_id,
            action="booking.expired",
            target_type="booking",
            target_id=booking_id,
        )
        await session.commit()
        raise ApiError(
            status_code=409,
            code="BOOKING_NOT_PAYABLE",
            message="Booking payment window has expired.",
        )
    if booking["status"] != "pending_payment":
        raise ApiError(
            status_code=409,
            code="BOOKING_NOT_PAYABLE",
            message="Booking is not payable in its current state.",
        )


async def apply_payment_event(
    session: SessionDep,
    *,
    payment_order: dict[str, object],
    payment: ProviderPayment,
) -> bool:
    """Apply provider truth and return whether the booking is confirmed after the event."""
    _validate_payment_against_order(payment_order, payment)

    if payment.status == "captured":
        captured_result = await session.execute(
            text(
                "SELECT id, provider_payment_id FROM payment_transactions "
                "WHERE payment_order_id=:payment_order_id AND status='captured' FOR UPDATE"
            ),
            {"payment_order_id": payment_order["id"]},
        )
        captured = captured_result.mappings().one_or_none()
        if captured is not None and captured["provider_payment_id"] != payment.id:
            raise ApiError(
                status_code=409,
                code="PAYMENT_ORDER_ALREADY_CAPTURED",
                message="Payment order already has a different captured payment.",
            )

    existing_result = await session.execute(
        text(
            "SELECT id, status FROM payment_transactions "
            "WHERE provider_payment_id=:provider_payment_id FOR UPDATE"
        ),
        {"provider_payment_id": payment.id},
    )
    existing = existing_result.mappings().one_or_none()
    if existing is None:
        transaction_id = uuid4()
        await session.execute(
            text(
                "INSERT INTO payment_transactions "
                "(id, payment_order_id, provider_payment_id, status, amount_minor, currency) "
                "VALUES (:id, :payment_order_id, :provider_payment_id, :status, :amount, :currency)"
            ),
            {
                "id": transaction_id,
                "payment_order_id": payment_order["id"],
                "provider_payment_id": payment.id,
                "status": payment.status,
                "amount": payment.amount_minor,
                "currency": payment.currency,
            },
        )
    else:
        transaction_id = existing["id"]
        prior_status = str(existing["status"])
        if prior_status == "captured":
            booking_status = await _booking_status(session, payment_order["booking_id"])
            return booking_status == "confirmed"
        if prior_status == "failed" and payment.status != "failed":
            return False
        await session.execute(
            text("UPDATE payment_transactions SET status=:status, updated_at=now() WHERE id=:id"),
            {"status": payment.status, "id": transaction_id},
        )

    if payment.status == "captured":
        await session.execute(
            text("UPDATE payment_orders SET status='paid', updated_at=now() WHERE id=:id"),
            {"id": payment_order["id"]},
        )
        await session.execute(
            text(
                "INSERT INTO payment_ledger_entries "
                "(id, booking_id, payment_order_id, payment_transaction_id, entry_type, "
                "amount_minor, currency, reference_type, reference_id) VALUES "
                "(:id, :booking_id, :payment_order_id, :transaction_id, 'payment_captured', "
                ":amount, :currency, 'payment_transaction', :reference_id) "
                "ON CONFLICT (entry_type, reference_type, reference_id) DO NOTHING"
            ),
            {
                "id": uuid4(),
                "booking_id": payment_order["booking_id"],
                "payment_order_id": payment_order["id"],
                "transaction_id": transaction_id,
                "amount": payment.amount_minor,
                "currency": payment.currency,
                "reference_id": transaction_id,
            },
        )
        await record_capture_financials(
            session,
            booking_id=cast(UUID, payment_order["booking_id"]),
            traveller_user_id=cast(UUID, payment_order["traveller_user_id"]),
            payment_transaction_id=cast(UUID, transaction_id),
        )
        booking_result = await session.execute(
            text("SELECT status, traveller_user_id FROM bookings WHERE id=:booking_id FOR UPDATE"),
            {"booking_id": payment_order["booking_id"]},
        )
        booking = booking_result.mappings().one()
        confirmed: bool = str(booking["status"]) == "confirmed"
        if booking["status"] == "pending_payment":
            await session.execute(
                text(
                    "UPDATE bookings SET status='confirmed', confirmed_at=now(), updated_at=now() "
                    "WHERE id=:booking_id"
                ),
                {"booking_id": payment_order["booking_id"]},
            )
            await append_audit_record(
                session,
                actor_user_id=None,
                subject_user_id=booking["traveller_user_id"],
                action="booking.confirmed",
                target_type="booking",
                target_id=cast(UUID, payment_order["booking_id"]),
            )
            confirmed = True
        elif booking["status"] != "confirmed":
            await append_audit_record(
                session,
                actor_user_id=None,
                subject_user_id=booking["traveller_user_id"],
                action="payment.capture_booking_conflict",
                target_type="payment_transaction",
                target_id=cast(UUID, transaction_id),
                metadata={"booking_status": str(booking["status"])},
            )
        await append_audit_record(
            session,
            actor_user_id=None,
            subject_user_id=cast(UUID, payment_order["traveller_user_id"]),
            action="payment.captured",
            target_type="payment_transaction",
            target_id=cast(UUID, transaction_id),
            metadata={"currency": payment.currency},
        )
        return confirmed

    if payment.status in {"authorized", "failed"}:
        await session.execute(
            text("UPDATE payment_orders SET status='attempted', updated_at=now() WHERE id=:id"),
            {"id": payment_order["id"]},
        )
    return False


async def _booking_status(session: SessionDep, booking_id: object) -> str:
    result = await session.execute(
        text("SELECT status FROM bookings WHERE id=:booking_id"),
        {"booking_id": booking_id},
    )
    return str(result.scalar_one())


async def apply_refund_result(
    session: SessionDep,
    *,
    refund_row: dict[str, object],
    provider_refund: ProviderRefund,
) -> bool:
    if provider_refund.payment_id != refund_row["provider_payment_id"]:
        raise ApiError(
            status_code=409,
            code="REFUND_PROVIDER_MISMATCH",
            message="Provider refund does not match the captured payment.",
        )
    if provider_refund.amount_minor != refund_row["amount_minor"]:
        raise ApiError(
            status_code=409,
            code="REFUND_AMOUNT_MISMATCH",
            message="Provider refund amount does not match the requested amount.",
        )
    if provider_refund.currency != refund_row["currency"]:
        raise ApiError(
            status_code=409,
            code="REFUND_CURRENCY_MISMATCH",
            message="Provider refund currency does not match the requested currency.",
        )

    current_status = str(refund_row["status"])
    if current_status == "processed":
        return False
    if current_status == "failed" and provider_refund.status != "failed":
        return False
    normalized = "processed" if provider_refund.status == "processed" else provider_refund.status
    if normalized not in {"pending", "processed", "failed"}:
        normalized = "pending"
    await session.execute(
        text(
            "UPDATE refunds SET provider_refund_id=:provider_refund_id, status=:status, "
            "updated_at=now() WHERE id=:id"
        ),
        {
            "provider_refund_id": provider_refund.id,
            "status": normalized,
            "id": refund_row["id"],
        },
    )
    if normalized != "processed":
        return False

    await session.execute(
        text(
            "INSERT INTO payment_ledger_entries "
            "(id, booking_id, payment_order_id, payment_transaction_id, refund_id, entry_type, "
            "amount_minor, currency, reference_type, reference_id) VALUES "
            "(:id, :booking_id, :payment_order_id, :transaction_id, :refund_id, "
            "'refund_processed', :amount, :currency, 'refund', :reference_id) "
            "ON CONFLICT (entry_type, reference_type, reference_id) DO NOTHING"
        ),
        {
            "id": uuid4(),
            "booking_id": refund_row["booking_id"],
            "payment_order_id": refund_row["payment_order_id"],
            "transaction_id": refund_row["payment_transaction_id"],
            "refund_id": refund_row["id"],
            "amount": refund_row["amount_minor"],
            "currency": refund_row["currency"],
            "reference_id": refund_row["id"],
        },
    )
    await record_refund_financials(
        session,
        booking_id=cast(UUID, refund_row["booking_id"]),
        refund_id=cast(UUID, refund_row["id"]),
        amount_minor=int(cast(int, refund_row["amount_minor"])),
        traveller_user_id=cast(UUID, refund_row["traveller_user_id"]),
    )
    total_result = await session.execute(
        text(
            "SELECT COALESCE(SUM(amount_minor),0) FROM refunds "
            "WHERE payment_transaction_id=:transaction_id AND status='processed'"
        ),
        {"transaction_id": refund_row["payment_transaction_id"]},
    )
    total_refunded = int(total_result.scalar_one())
    if total_refunded >= cast(int, refund_row["captured_amount_minor"]):
        booking_result = await session.execute(
            text("SELECT allocation_id, status FROM bookings WHERE id=:id FOR UPDATE"),
            {"id": refund_row["booking_id"]},
        )
        booking = booking_result.mappings().one()
        if booking["status"] == "confirmed":
            await session.execute(
                text(
                    "UPDATE bookings SET status='cancelled', cancelled_at=now(), updated_at=now() "
                    "WHERE id=:id"
                ),
                {"id": refund_row["booking_id"]},
            )
            await session.execute(
                text("UPDATE inventory_allocations SET state='released' WHERE id=:id"),
                {"id": booking["allocation_id"]},
            )
    await append_audit_record(
        session,
        actor_user_id=None,
        subject_user_id=cast(UUID, refund_row["traveller_user_id"]),
        action="refund.processed",
        target_type="refund",
        target_id=cast(UUID, refund_row["id"]),
        metadata={"currency": str(refund_row["currency"])},
    )
    return True


async def process_provider_webhook_event(
    session: SessionDep,
    *,
    provider_name: str,
    event: ProviderWebhookEvent,
) -> str:
    if event.event_type in {"payment.authorized", "payment.captured", "payment.failed"}:
        if (
            event.order_id is None
            or event.payment_id is None
            or event.amount_minor is None
            or event.currency is None
        ):
            raise ApiError(
                status_code=400,
                code="PAYMENT_WEBHOOK_INVALID",
                message="Payment webhook is missing required fields.",
            )
        order_result = await session.execute(
            text(
                "SELECT id, booking_id, traveller_user_id, provider_order_id, amount_minor, "
                "currency, status FROM payment_orders WHERE provider=:provider "
                "AND provider_order_id=:provider_order_id FOR UPDATE"
            ),
            {"provider": provider_name, "provider_order_id": event.order_id},
        )
        order = order_result.mappings().one_or_none()
        if order is None:
            raise ApiError(
                status_code=404,
                code="PAYMENT_ORDER_NOT_FOUND",
                message="Payment order not found.",
            )
        status = {
            "payment.authorized": "authorized",
            "payment.captured": "captured",
            "payment.failed": "failed",
        }[event.event_type]
        await apply_payment_event(
            session,
            payment_order=dict(order),
            payment=ProviderPayment(
                id=event.payment_id,
                order_id=event.order_id,
                amount_minor=event.amount_minor,
                currency=event.currency,
                status=status,
            ),
        )
        return "processed"

    if event.event_type in {"refund.processed", "refund.failed"}:
        if event.refund_id is None:
            raise ApiError(
                status_code=400,
                code="REFUND_WEBHOOK_INVALID",
                message="Refund webhook is missing its provider refund identifier.",
            )
        result = await session.execute(
            text(
                "SELECT r.id, r.booking_id, r.payment_transaction_id, r.traveller_user_id, "
                "r.amount_minor, r.currency, r.status, t.payment_order_id, "
                "t.provider_payment_id, t.amount_minor AS captured_amount_minor "
                "FROM refunds r JOIN payment_transactions t ON t.id=r.payment_transaction_id "
                "JOIN payment_orders po ON po.id=t.payment_order_id "
                "WHERE po.provider=:provider AND r.provider_refund_id=:provider_refund_id "
                "FOR UPDATE OF r"
            ),
            {"provider": provider_name, "provider_refund_id": event.refund_id},
        )
        refund = result.mappings().one_or_none()
        if refund is None:
            raise ApiError(status_code=404, code="REFUND_NOT_FOUND", message="Refund not found.")
        await apply_refund_result(
            session,
            refund_row=dict(refund),
            provider_refund=ProviderRefund(
                id=event.refund_id,
                payment_id=str(refund["provider_payment_id"]),
                amount_minor=int(refund["amount_minor"]),
                currency=str(refund["currency"]),
                status="processed" if event.event_type == "refund.processed" else "failed",
            ),
        )
        return "processed"

    return "ignored"


async def reconcile_booking(
    session: SessionDep,
    *,
    provider: PaymentProvider,
    booking_id: UUID,
) -> list[str]:
    result = await session.execute(
        text(
            "SELECT po.id, po.provider_order_id, po.amount_minor, po.currency, po.status, "
            "b.status AS booking_status FROM payment_orders po "
            "JOIN bookings b ON b.id=po.booking_id "
            "WHERE po.booking_id=:booking_id AND po.provider=:provider"
        ),
        {"booking_id": booking_id, "provider": provider.name},
    )
    order = result.mappings().one_or_none()
    if order is None:
        return ["local_payment_order_missing"]
    provider_order_id = order["provider_order_id"]
    if not isinstance(provider_order_id, str):
        return ["provider_order_id_missing"]
    try:
        provider_order = await provider.fetch_order(provider_order_id)
    except PaymentProviderError as exc:
        raise provider_error(exc) from exc

    reasons: list[str] = []
    if provider_order.amount_minor != order["amount_minor"]:
        reasons.append("order_amount_mismatch")
    if provider_order.currency != order["currency"]:
        reasons.append("order_currency_mismatch")
    if provider_order.status == "paid" and order["status"] != "paid":
        reasons.append("provider_paid_local_not_paid")
    if order["status"] == "paid" and provider_order.status != "paid":
        reasons.append("local_paid_provider_not_paid")
    if order["status"] == "paid" and order["booking_status"] != "confirmed":
        reasons.append("paid_order_booking_not_confirmed")
    return reasons


def _validate_payment_against_order(
    payment_order: dict[str, object], payment: ProviderPayment
) -> None:
    if payment.order_id != payment_order["provider_order_id"]:
        raise ApiError(
            status_code=409,
            code="PAYMENT_ORDER_MISMATCH",
            message="Provider payment does not belong to this payment order.",
        )
    if payment.amount_minor != payment_order["amount_minor"]:
        raise ApiError(
            status_code=409,
            code="PAYMENT_AMOUNT_MISMATCH",
            message="Provider payment amount does not match the booking amount.",
        )
    if payment.currency != payment_order["currency"]:
        raise ApiError(
            status_code=409,
            code="PAYMENT_CURRENCY_MISMATCH",
            message="Provider payment currency does not match the booking currency.",
        )
