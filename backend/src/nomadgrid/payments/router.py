from __future__ import annotations

import hashlib
import json
from enum import StrEnum
from uuid import UUID, uuid4

from fastapi import APIRouter, Header, Request, Response
from pydantic import BaseModel, Field
from sqlalchemy import text

from nomadgrid.commercial.service import get_or_create_booking_commercial_snapshot
from nomadgrid.identity.dependencies import CurrentUserDep, SessionDep
from nomadgrid.identity.types import UserRole
from nomadgrid.payments.dependencies import PaymentProviderDep
from nomadgrid.payments.provider import PaymentProvider, PaymentProviderError
from nomadgrid.payments.service import (
    apply_payment_event,
    apply_refund_result,
    expire_booking_if_due,
    process_provider_webhook_event,
    provider_error,
    reconcile_booking,
)
from nomadgrid.shared.audit import append_audit_record
from nomadgrid.shared.errors import ApiError

router = APIRouter(prefix="/v1/me", tags=["payments"])
webhook_router = APIRouter(prefix="/v1/payments/webhooks", tags=["payment-webhooks"])
admin_router = APIRouter(prefix="/v1/admin/payments", tags=["admin-payments"])


class PaymentOrderStatus(StrEnum):
    CREATED = "created"
    ATTEMPTED = "attempted"
    PAID = "paid"
    CLOSED = "closed"


class RefundStatus(StrEnum):
    PENDING = "pending"
    PROCESSED = "processed"
    FAILED = "failed"


class PaymentOrderResponse(BaseModel):
    id: UUID
    booking_id: UUID
    provider: str
    provider_order_id: str
    amount_minor: int
    currency: str
    status: PaymentOrderStatus
    checkout_key_id: str


class CheckoutVerification(BaseModel):
    provider_payment_id: str = Field(min_length=3, max_length=120)
    provider_signature: str = Field(min_length=16, max_length=256)


class RefundCreate(BaseModel):
    amount_minor: int | None = Field(default=None, ge=1, le=100_000_000)
    reason: str | None = Field(default=None, max_length=500)


class RefundResponse(BaseModel):
    id: UUID
    booking_id: UUID
    amount_minor: int
    currency: str
    status: RefundStatus
    provider_refund_id: str | None


class ReconciliationResponse(BaseModel):
    booking_id: UUID
    ok: bool
    reasons: list[str]


def _require_admin(current_user: CurrentUserDep) -> None:
    if UserRole.ADMIN not in current_user.roles:
        raise ApiError(status_code=403, code="ADMIN_REQUIRED", message="Admin role required.")


async def _load_payment_order(
    session: SessionDep, *, payment_order_id: UUID, traveller_user_id: UUID
) -> dict[str, object]:
    result = await session.execute(
        text(
            "SELECT id, booking_id, traveller_user_id, provider, provider_order_id, "
            "amount_minor, currency, status FROM payment_orders "
            "WHERE id=:id AND traveller_user_id=:user_id"
        ),
        {"id": payment_order_id, "user_id": traveller_user_id},
    )
    row = result.mappings().one_or_none()
    if row is None:
        raise ApiError(
            status_code=404,
            code="PAYMENT_ORDER_NOT_FOUND",
            message="Payment order not found.",
        )
    return dict(row)


def _order_response(row: dict[str, object], provider: PaymentProvider) -> PaymentOrderResponse:
    provider_order_id = row["provider_order_id"]
    if not isinstance(provider_order_id, str):
        raise ApiError(
            status_code=409,
            code="PAYMENT_ORDER_INCOMPLETE",
            message="Payment order has no provider identifier.",
        )
    return PaymentOrderResponse.model_validate(
        {
            "id": row["id"],
            "booking_id": row["booking_id"],
            "provider": str(row["provider"]),
            "provider_order_id": provider_order_id,
            "amount_minor": row["amount_minor"],
            "currency": str(row["currency"]),
            "status": str(row["status"]),
            "checkout_key_id": provider.checkout_key_id,
        }
    )


@router.post(
    "/bookings/{booking_id}/payment-order",
    response_model=PaymentOrderResponse,
    status_code=201,
    operation_id="createMyBookingPaymentOrder",
)
async def create_payment_order(
    booking_id: UUID,
    session: SessionDep,
    current_user: CurrentUserDep,
    provider: PaymentProviderDep,
    idempotency_key: str = Header(alias="X-Idempotency-Key", min_length=8, max_length=120),
) -> PaymentOrderResponse:
    await expire_booking_if_due(session, booking_id=booking_id, traveller_user_id=current_user.id)
    existing_result = await session.execute(
        text(
            "SELECT id, booking_id, traveller_user_id, provider, provider_order_id, "
            "amount_minor, currency, status, idempotency_key FROM payment_orders "
            "WHERE traveller_user_id=:user_id AND idempotency_key=:key"
        ),
        {"user_id": current_user.id, "key": idempotency_key},
    )
    existing = existing_result.mappings().one_or_none()
    if existing is not None:
        if existing["booking_id"] != booking_id:
            raise ApiError(
                status_code=409,
                code="IDEMPOTENCY_KEY_REUSED",
                message="Idempotency key was already used for another payment order.",
            )
        await session.commit()
        return _order_response(dict(existing), provider)

    booking_order = await session.execute(
        text(
            "SELECT id, booking_id, traveller_user_id, provider, provider_order_id, "
            "amount_minor, currency, status, idempotency_key FROM payment_orders "
            "WHERE booking_id=:booking_id"
        ),
        {"booking_id": booking_id},
    )
    if booking_order.mappings().one_or_none() is not None:
        raise ApiError(
            status_code=409,
            code="PAYMENT_ORDER_EXISTS",
            message="Booking already has a payment order; retry with the original idempotency key.",
        )

    snapshot = await get_or_create_booking_commercial_snapshot(
        session,
        booking_id=booking_id,
        traveller_user_id=current_user.id,
    )
    internal_id = uuid4()
    try:
        provider_order = await provider.create_order(
            amount_minor=snapshot.gross_collected_minor,
            currency=snapshot.currency,
            receipt=f"ng-{internal_id.hex}",
            notes={"booking_id": str(booking_id)},
        )
    except PaymentProviderError as exc:
        await session.rollback()
        raise provider_error(exc) from exc
    if (
        provider_order.amount_minor != snapshot.gross_collected_minor
        or provider_order.currency != snapshot.currency
    ):
        await session.rollback()
        raise ApiError(
            status_code=502,
            code="PAYMENT_PROVIDER_ORDER_MISMATCH",
            message="Payment provider returned an order with unexpected money fields.",
        )
    await session.execute(
        text(
            "INSERT INTO payment_orders "
            "(id, booking_id, traveller_user_id, provider, provider_order_id, amount_minor, "
            "currency, status, idempotency_key) VALUES "
            "(:id, :booking_id, :user_id, :provider, :provider_order_id, :amount_minor, "
            ":currency, 'created', :idempotency_key)"
        ),
        {
            "id": internal_id,
            "booking_id": booking_id,
            "user_id": current_user.id,
            "provider": provider.name,
            "provider_order_id": provider_order.id,
            "amount_minor": snapshot.gross_collected_minor,
            "currency": snapshot.currency,
            "idempotency_key": idempotency_key,
        },
    )
    await append_audit_record(
        session,
        actor_user_id=current_user.id,
        subject_user_id=current_user.id,
        action="payment.order_created",
        target_type="payment_order",
        target_id=internal_id,
        metadata={"currency": snapshot.currency},
    )
    await session.commit()
    row = await _load_payment_order(
        session, payment_order_id=internal_id, traveller_user_id=current_user.id
    )
    return _order_response(row, provider)


@router.get(
    "/bookings/{booking_id}/payment-order",
    response_model=PaymentOrderResponse,
    operation_id="getMyBookingPaymentOrder",
)
async def get_payment_order(
    booking_id: UUID,
    session: SessionDep,
    current_user: CurrentUserDep,
    provider: PaymentProviderDep,
) -> PaymentOrderResponse:
    result = await session.execute(
        text(
            "SELECT id, booking_id, traveller_user_id, provider, provider_order_id, "
            "amount_minor, currency, status FROM payment_orders "
            "WHERE booking_id=:booking_id AND traveller_user_id=:user_id"
        ),
        {"booking_id": booking_id, "user_id": current_user.id},
    )
    row = result.mappings().one_or_none()
    if row is None:
        raise ApiError(
            status_code=404,
            code="PAYMENT_ORDER_NOT_FOUND",
            message="Payment order not found.",
        )
    return _order_response(dict(row), provider)


@router.post(
    "/payment-orders/{payment_order_id}/verify-checkout",
    response_model=PaymentOrderResponse,
    operation_id="verifyMyPaymentCheckout",
)
async def verify_checkout(
    payment_order_id: UUID,
    payload: CheckoutVerification,
    session: SessionDep,
    current_user: CurrentUserDep,
    provider: PaymentProviderDep,
) -> PaymentOrderResponse:
    row = await _load_payment_order(
        session,
        payment_order_id=payment_order_id,
        traveller_user_id=current_user.id,
    )
    if row["provider"] != provider.name:
        raise ApiError(
            status_code=409,
            code="PAYMENT_PROVIDER_MISMATCH",
            message="Payment order belongs to a different provider.",
        )
    provider_order_id = row["provider_order_id"]
    if not isinstance(provider_order_id, str):
        raise ApiError(
            status_code=409,
            code="PAYMENT_ORDER_INCOMPLETE",
            message="Payment order has no provider identifier.",
        )
    if not provider.verify_checkout_signature(
        order_id=provider_order_id,
        payment_id=payload.provider_payment_id,
        signature=payload.provider_signature,
    ):
        raise ApiError(
            status_code=400,
            code="PAYMENT_SIGNATURE_INVALID",
            message="Payment checkout signature is invalid.",
        )
    try:
        payment = await provider.fetch_payment(payload.provider_payment_id)
    except PaymentProviderError as exc:
        raise provider_error(exc) from exc
    if payment.status != "captured":
        raise ApiError(
            status_code=409,
            code="PAYMENT_NOT_CAPTURED",
            message="Payment is authentic but not captured.",
        )
    confirmed = await apply_payment_event(session, payment_order=row, payment=payment)
    await session.commit()
    if not confirmed:
        raise ApiError(
            status_code=409,
            code="PAYMENT_CAPTURED_BOOKING_CONFLICT",
            message=(
                "Payment was captured but the booking could not be confirmed; "
                "reconciliation is required."
            ),
        )
    refreshed = await _load_payment_order(
        session,
        payment_order_id=payment_order_id,
        traveller_user_id=current_user.id,
    )
    return _order_response(refreshed, provider)


@router.post(
    "/bookings/{booking_id}/refunds",
    response_model=RefundResponse,
    status_code=201,
    operation_id="createMyBookingRefund",
)
async def create_refund(
    booking_id: UUID,
    payload: RefundCreate,
    session: SessionDep,
    current_user: CurrentUserDep,
    provider: PaymentProviderDep,
    idempotency_key: str = Header(alias="X-Idempotency-Key", min_length=10, max_length=120),
) -> RefundResponse:
    existing_result = await session.execute(
        text(
            "SELECT id, booking_id, amount_minor, currency, status, provider_refund_id "
            "FROM refunds WHERE traveller_user_id=:user_id AND idempotency_key=:key"
        ),
        {"user_id": current_user.id, "key": idempotency_key},
    )
    existing = existing_result.mappings().one_or_none()
    if existing is not None:
        if existing["booking_id"] != booking_id:
            raise ApiError(
                status_code=409,
                code="IDEMPOTENCY_KEY_REUSED",
                message="Idempotency key was already used for another refund.",
            )
        requested = payload.amount_minor
        if requested is not None and requested != existing["amount_minor"]:
            raise ApiError(
                status_code=409,
                code="IDEMPOTENCY_KEY_REUSED",
                message="Idempotency key was reused with a different refund amount.",
            )
        return RefundResponse.model_validate(dict(existing))

    result = await session.execute(
        text(
            "SELECT b.id AS booking_id, b.status AS booking_status, b.traveller_user_id, "
            "po.id AS payment_order_id, po.provider, po.currency, "
            "pt.id AS payment_transaction_id, pt.provider_payment_id, "
            "pt.amount_minor AS captured_amount_minor FROM bookings b "
            "JOIN payment_orders po ON po.booking_id=b.id AND po.status='paid' "
            "JOIN payment_transactions pt ON pt.payment_order_id=po.id AND pt.status='captured' "
            "WHERE b.id=:booking_id AND b.traveller_user_id=:user_id FOR UPDATE OF b, pt"
        ),
        {"booking_id": booking_id, "user_id": current_user.id},
    )
    payment = result.mappings().one_or_none()
    if payment is None:
        raise ApiError(
            status_code=404,
            code="CAPTURED_PAYMENT_NOT_FOUND",
            message="Captured payment not found for this booking.",
        )
    if payment["booking_status"] != "confirmed":
        raise ApiError(
            status_code=409,
            code="BOOKING_NOT_REFUNDABLE",
            message="Booking is not refundable in its current state.",
        )
    if payment["provider"] != provider.name:
        raise ApiError(
            status_code=409,
            code="PAYMENT_PROVIDER_MISMATCH",
            message="Captured payment belongs to a different provider.",
        )
    used_result = await session.execute(
        text(
            "SELECT COALESCE(SUM(amount_minor),0) FROM refunds "
            "WHERE payment_transaction_id=:transaction_id AND status IN ('pending','processed')"
        ),
        {"transaction_id": payment["payment_transaction_id"]},
    )
    used = int(used_result.scalar_one())
    remaining = int(payment["captured_amount_minor"]) - used
    amount = remaining if payload.amount_minor is None else payload.amount_minor
    if amount <= 0 or amount > remaining:
        raise ApiError(
            status_code=409,
            code="REFUND_AMOUNT_EXCEEDS_CAPTURED",
            message="Refund amount exceeds the remaining captured amount.",
        )
    earning_state_result = await session.execute(
        text("SELECT state FROM supplier_earnings WHERE booking_id=:booking_id FOR UPDATE"),
        {"booking_id": booking_id},
    )
    earning_state = earning_state_result.scalar_one_or_none()
    if earning_state in {"settling", "settled"}:
        raise ApiError(
            status_code=409,
            code="REFUND_REQUIRES_FINANCE_REVIEW",
            message=("Supplier settlement has started; this refund requires finance review."),
        )
    try:
        provider_refund = await provider.create_refund(
            payment_id=str(payment["provider_payment_id"]),
            amount_minor=amount,
            idempotency_key=idempotency_key,
            notes={"booking_id": str(booking_id)},
        )
    except PaymentProviderError as exc:
        await session.rollback()
        raise provider_error(exc) from exc
    refund_id = uuid4()
    await session.execute(
        text(
            "INSERT INTO refunds "
            "(id, booking_id, payment_transaction_id, traveller_user_id, provider_refund_id, "
            "amount_minor, currency, status, idempotency_key, reason) VALUES "
            "(:id, :booking_id, :transaction_id, :user_id, :provider_refund_id, :amount, "
            ":currency, 'pending', :idempotency_key, :reason)"
        ),
        {
            "id": refund_id,
            "booking_id": booking_id,
            "transaction_id": payment["payment_transaction_id"],
            "user_id": current_user.id,
            "provider_refund_id": provider_refund.id,
            "amount": amount,
            "currency": payment["currency"],
            "idempotency_key": idempotency_key,
            "reason": payload.reason,
        },
    )
    refund_row = {
        "id": refund_id,
        "booking_id": booking_id,
        "payment_transaction_id": payment["payment_transaction_id"],
        "traveller_user_id": current_user.id,
        "amount_minor": amount,
        "currency": payment["currency"],
        "status": "pending",
        "payment_order_id": payment["payment_order_id"],
        "provider_payment_id": payment["provider_payment_id"],
        "captured_amount_minor": payment["captured_amount_minor"],
    }
    await apply_refund_result(session, refund_row=refund_row, provider_refund=provider_refund)
    await append_audit_record(
        session,
        actor_user_id=current_user.id,
        subject_user_id=current_user.id,
        action="refund.requested",
        target_type="refund",
        target_id=refund_id,
        metadata={"currency": str(payment["currency"])},
    )
    await session.commit()
    refreshed = await session.execute(
        text(
            "SELECT id, booking_id, amount_minor, currency, status, provider_refund_id "
            "FROM refunds WHERE id=:id"
        ),
        {"id": refund_id},
    )
    return RefundResponse.model_validate(dict(refreshed.mappings().one()))


@router.get(
    "/bookings/{booking_id}/refunds",
    response_model=list[RefundResponse],
    operation_id="listMyBookingRefunds",
)
async def list_refunds(
    booking_id: UUID, session: SessionDep, current_user: CurrentUserDep
) -> list[RefundResponse]:
    result = await session.execute(
        text(
            "SELECT id, booking_id, amount_minor, currency, status, provider_refund_id "
            "FROM refunds WHERE booking_id=:booking_id AND traveller_user_id=:user_id "
            "ORDER BY created_at, id"
        ),
        {"booking_id": booking_id, "user_id": current_user.id},
    )
    return [RefundResponse.model_validate(dict(row)) for row in result.mappings().all()]


@webhook_router.post("/{provider_name}", status_code=204, operation_id="receivePaymentWebhook")
async def payment_webhook(
    provider_name: str,
    request: Request,
    session: SessionDep,
    provider: PaymentProviderDep,
) -> Response:
    if provider_name != provider.name:
        raise ApiError(
            status_code=404,
            code="PAYMENT_PROVIDER_NOT_FOUND",
            message="Payment provider not found.",
        )
    signature = request.headers.get("X-Razorpay-Signature")
    event_id = request.headers.get("X-Razorpay-Event-Id")
    if not signature or not event_id:
        raise ApiError(
            status_code=400,
            code="PAYMENT_WEBHOOK_HEADERS_REQUIRED",
            message="Payment webhook signature and event ID are required.",
        )
    body = await request.body()
    if not provider.verify_webhook_signature(body=body, signature=signature):
        raise ApiError(
            status_code=400,
            code="PAYMENT_WEBHOOK_SIGNATURE_INVALID",
            message="Payment webhook signature is invalid.",
        )
    try:
        decoded = json.loads(body)
    except json.JSONDecodeError as exc:
        raise ApiError(
            status_code=400,
            code="PAYMENT_WEBHOOK_INVALID_JSON",
            message="Payment webhook body is invalid JSON.",
        ) from exc
    if not isinstance(decoded, dict):
        raise ApiError(
            status_code=400,
            code="PAYMENT_WEBHOOK_INVALID_JSON",
            message="Payment webhook body must be a JSON object.",
        )
    try:
        event = provider.parse_webhook(decoded)
    except PaymentProviderError as exc:
        raise ApiError(
            status_code=400,
            code="PAYMENT_WEBHOOK_INVALID",
            message="Payment webhook payload is invalid.",
        ) from exc
    payload_hash = hashlib.sha256(body).hexdigest()
    inserted = await session.execute(
        text(
            "INSERT INTO payment_webhook_events "
            "(id, provider, event_id, event_type, payload_sha256, status) VALUES "
            "(:id, :provider, :event_id, :event_type, :payload_hash, 'received') "
            "ON CONFLICT (provider, event_id) DO NOTHING RETURNING id"
        ),
        {
            "id": uuid4(),
            "provider": provider.name,
            "event_id": event_id,
            "event_type": event.event_type,
            "payload_hash": payload_hash,
        },
    )
    if inserted.scalar_one_or_none() is None:
        duplicate = await session.execute(
            text(
                "SELECT payload_sha256, status FROM payment_webhook_events "
                "WHERE provider=:provider AND event_id=:event_id FOR UPDATE"
            ),
            {"provider": provider.name, "event_id": event_id},
        )
        prior = duplicate.mappings().one()
        if prior["payload_sha256"] != payload_hash:
            raise ApiError(
                status_code=409,
                code="PAYMENT_WEBHOOK_EVENT_COLLISION",
                message="Webhook event ID was reused with a different payload.",
            )
        if prior["status"] in {"processed", "ignored"}:
            await session.commit()
            return Response(status_code=204)
        await session.execute(
            text(
                "UPDATE payment_webhook_events SET status='received', last_error=NULL "
                "WHERE provider=:provider AND event_id=:event_id"
            ),
            {"provider": provider.name, "event_id": event_id},
        )
    try:
        status = await process_provider_webhook_event(
            session, provider_name=provider.name, event=event
        )
    except ApiError as exc:
        await session.execute(
            text(
                "UPDATE payment_webhook_events SET status='failed', last_error=:error, "
                "processed_at=now() WHERE provider=:provider AND event_id=:event_id"
            ),
            {"error": exc.code, "provider": provider.name, "event_id": event_id},
        )
        await session.commit()
        raise
    await session.execute(
        text(
            "UPDATE payment_webhook_events SET status=:status, processed_at=now() "
            "WHERE provider=:provider AND event_id=:event_id"
        ),
        {"status": status, "provider": provider.name, "event_id": event_id},
    )
    await session.commit()
    return Response(status_code=204)


@admin_router.get(
    "/reconciliation/{booking_id}",
    response_model=ReconciliationResponse,
    operation_id="reconcileBookingPayment",
)
async def payment_reconciliation(
    booking_id: UUID,
    session: SessionDep,
    current_user: CurrentUserDep,
    provider: PaymentProviderDep,
) -> ReconciliationResponse:
    _require_admin(current_user)
    reasons = await reconcile_booking(session, provider=provider, booking_id=booking_id)
    return ReconciliationResponse(booking_id=booking_id, ok=not reasons, reasons=reasons)
