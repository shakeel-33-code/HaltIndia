from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

from fastapi import APIRouter, Header, Response
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from nomadgrid.identity.dependencies import CurrentUserDep, SessionDep
from nomadgrid.identity.types import UserRole
from nomadgrid.membership.types import (
    CollectionCreate,
    CollectionItemCreate,
    CollectionItemResponse,
    CollectionResponse,
    JournalEntryCreate,
    JournalEntryResponse,
    MembershipCheckoutResponse,
    MembershipCheckoutVerification,
    MembershipPlanCreate,
    MembershipPlanResponse,
    MembershipPlanStateUpdate,
    MembershipSubscriptionResponse,
    RetentionSummary,
)
from nomadgrid.payments.dependencies import PaymentProviderDep
from nomadgrid.payments.provider import PaymentProviderError
from nomadgrid.payments.service import provider_error
from nomadgrid.shared.audit import append_audit_record
from nomadgrid.shared.errors import ApiError

public_router = APIRouter(prefix="/v1/membership", tags=["membership"])
me_router = APIRouter(prefix="/v1/me/membership", tags=["membership"])
retention_router = APIRouter(prefix="/v1/me/retention", tags=["retention"])
admin_router = APIRouter(prefix="/v1/admin/membership", tags=["admin-membership"])


def _require_admin(current_user: CurrentUserDep) -> None:
    if UserRole.ADMIN not in current_user.roles:
        raise ApiError(status_code=403, code="ADMIN_REQUIRED", message="Admin role required.")


def _plan(row: object) -> MembershipPlanResponse:
    data = dict(row)  # type: ignore[arg-type]
    return MembershipPlanResponse.model_validate(data)


async def _load_subscription(
    session: SessionDep, user_id: UUID, subscription_id: UUID | None = None
) -> MembershipSubscriptionResponse | None:
    predicate = "s.user_id=:uid"
    params: dict[str, object] = {"uid": user_id}
    if subscription_id is not None:
        predicate += " AND s.id=:sid"
        params["sid"] = subscription_id
    result = await session.execute(
        text(
            "SELECT s.id,s.plan_id,p.code AS plan_code,p.name AS plan_name,s.state,s.starts_at,"
            "s.current_period_end,s.cancelled_at FROM membership_subscriptions s "
            "JOIN membership_plans p ON p.id=s.plan_id WHERE "
            + predicate
            + " ORDER BY s.created_at DESC LIMIT 1"
        ),
        params,
    )
    row = result.mappings().one_or_none()
    if row is None:
        return None
    entitlements = await session.execute(
        text(
            "SELECT entitlement_code,entitlement_value FROM membership_subscription_entitlements "
            "WHERE subscription_id=:sid ORDER BY entitlement_code"
        ),
        {"sid": row["id"]},
    )
    values = {str(item["entitlement_code"]): item["entitlement_value"] for item in entitlements.mappings().all()}
    return MembershipSubscriptionResponse.model_validate({**dict(row), "entitlements": values})


@public_router.get("/plans", response_model=list[MembershipPlanResponse], operation_id="listMembershipPlans")
async def list_plans(session: SessionDep) -> list[MembershipPlanResponse]:
    result = await session.execute(
        text(
            "SELECT id,code,name,description,price_minor,currency,period_days,entitlements,state,created_at "
            "FROM membership_plans WHERE state='active' ORDER BY price_minor,code"
        )
    )
    return [_plan(row) for row in result.mappings().all()]


@admin_router.post("/plans", response_model=MembershipPlanResponse, status_code=201, operation_id="createMembershipPlan")
async def create_plan(
    payload: MembershipPlanCreate, session: SessionDep, current_user: CurrentUserDep
) -> MembershipPlanResponse:
    _require_admin(current_user)
    plan_id = uuid4()
    try:
        await session.execute(
            text(
                "INSERT INTO membership_plans "
                "(id,code,name,description,price_minor,currency,period_days,entitlements,created_by_user_id) "
                "VALUES (:id,:code,:name,:description,:price,:currency,:days,CAST(:entitlements AS jsonb),:uid)"
            ),
            {
                "id": plan_id,
                "code": payload.code,
                "name": payload.name,
                "description": payload.description,
                "price": payload.price_minor,
                "currency": payload.currency,
                "days": payload.period_days,
                "entitlements": json.dumps(payload.entitlements, separators=(",", ":"), sort_keys=True),
                "uid": current_user.id,
            },
        )
    except IntegrityError as exc:
        await session.rollback()
        raise ApiError(status_code=409, code="MEMBERSHIP_PLAN_EXISTS", message="Membership plan code already exists.") from exc
    await session.commit()
    result = await session.execute(
        text("SELECT id,code,name,description,price_minor,currency,period_days,entitlements,state,created_at FROM membership_plans WHERE id=:id"),
        {"id": plan_id},
    )
    return _plan(result.mappings().one())


@admin_router.patch("/plans/{plan_id}/state", response_model=MembershipPlanResponse, operation_id="updateMembershipPlanState")
async def update_plan_state(
    plan_id: UUID,
    payload: MembershipPlanStateUpdate,
    session: SessionDep,
    current_user: CurrentUserDep,
) -> MembershipPlanResponse:
    _require_admin(current_user)
    updated = await session.execute(
        text("UPDATE membership_plans SET state=:state,updated_at=now() WHERE id=:id RETURNING id"),
        {"id": plan_id, "state": payload.state.value},
    )
    if updated.scalar_one_or_none() is None:
        raise ApiError(status_code=404, code="MEMBERSHIP_PLAN_NOT_FOUND", message="Membership plan not found.")
    await session.commit()
    result = await session.execute(
        text("SELECT id,code,name,description,price_minor,currency,period_days,entitlements,state,created_at FROM membership_plans WHERE id=:id"),
        {"id": plan_id},
    )
    return _plan(result.mappings().one())


@me_router.get("/status", response_model=MembershipSubscriptionResponse | None, operation_id="getMyMembership")
async def my_membership(session: SessionDep, current_user: CurrentUserDep) -> MembershipSubscriptionResponse | None:
    await session.execute(
        text(
            "UPDATE membership_subscriptions SET state='expired',updated_at=now() "
            "WHERE user_id=:uid AND state IN ('active','cancel_at_period_end') AND current_period_end<=now()"
        ),
        {"uid": current_user.id},
    )
    await session.commit()
    return await _load_subscription(session, current_user.id)


@me_router.post("/plans/{plan_code}/checkout", response_model=MembershipCheckoutResponse, status_code=201, operation_id="createMyMembershipCheckout")
async def create_membership_checkout(
    plan_code: str,
    session: SessionDep,
    current_user: CurrentUserDep,
    provider: PaymentProviderDep,
    idempotency_key: str = Header(alias="X-Idempotency-Key", min_length=8, max_length=120),
) -> MembershipCheckoutResponse:
    existing = await session.execute(
        text(
            "SELECT c.id,c.subscription_id,c.provider,c.provider_order_id,c.amount_minor,c.currency,c.status "
            "FROM membership_checkout_orders c WHERE c.user_id=:uid AND c.idempotency_key=:key"
        ),
        {"uid": current_user.id, "key": idempotency_key},
    )
    row = existing.mappings().one_or_none()
    if row is not None:
        return MembershipCheckoutResponse.model_validate({**dict(row), "checkout_key_id": provider.checkout_key_id})
    open_subscription = await session.execute(
        text("SELECT id FROM membership_subscriptions WHERE user_id=:uid AND state IN ('pending_payment','active','cancel_at_period_end')"),
        {"uid": current_user.id},
    )
    if open_subscription.scalar_one_or_none() is not None:
        raise ApiError(status_code=409, code="MEMBERSHIP_ALREADY_OPEN", message="An active or pending membership already exists.")
    plan_result = await session.execute(
        text("SELECT id,code,name,price_minor,currency,period_days,entitlements FROM membership_plans WHERE code=:code AND state='active'"),
        {"code": plan_code},
    )
    plan = plan_result.mappings().one_or_none()
    if plan is None:
        raise ApiError(status_code=404, code="MEMBERSHIP_PLAN_NOT_FOUND", message="Active membership plan not found.")
    subscription_id = uuid4()
    checkout_id = uuid4()
    try:
        order = await provider.create_order(
            amount_minor=int(plan["price_minor"]),
            currency=str(plan["currency"]),
            receipt=f"ng-member-{checkout_id.hex}",
            notes={"membership_subscription_id": str(subscription_id), "plan_code": str(plan["code"])},
        )
    except PaymentProviderError as exc:
        await session.rollback()
        raise provider_error(exc) from exc
    if order.amount_minor != int(plan["price_minor"]) or order.currency != str(plan["currency"]):
        raise ApiError(status_code=502, code="MEMBERSHIP_PROVIDER_ORDER_MISMATCH", message="Payment provider returned unexpected membership money fields.")
    await session.execute(
        text("INSERT INTO membership_subscriptions (id,user_id,plan_id) VALUES (:id,:uid,:plan_id)"),
        {"id": subscription_id, "uid": current_user.id, "plan_id": plan["id"]},
    )
    await session.execute(
        text(
            "INSERT INTO membership_checkout_orders "
            "(id,subscription_id,user_id,provider,provider_order_id,amount_minor,currency,idempotency_key) "
            "VALUES (:id,:sid,:uid,:provider,:provider_order_id,:amount,:currency,:key)"
        ),
        {
            "id": checkout_id,
            "sid": subscription_id,
            "uid": current_user.id,
            "provider": provider.name,
            "provider_order_id": order.id,
            "amount": plan["price_minor"],
            "currency": plan["currency"],
            "key": idempotency_key,
        },
    )
    await append_audit_record(
        session,
        actor_user_id=current_user.id,
        subject_user_id=current_user.id,
        action="membership.checkout_created",
        target_type="membership_subscription",
        target_id=subscription_id,
        metadata={"plan_code": str(plan["code"])},
    )
    await session.commit()
    return MembershipCheckoutResponse(
        id=checkout_id,
        subscription_id=subscription_id,
        provider=provider.name,
        provider_order_id=order.id,
        amount_minor=int(plan["price_minor"]),
        currency=str(plan["currency"]),
        status="created",
        checkout_key_id=provider.checkout_key_id,
    )


@me_router.post("/checkouts/{checkout_id}/verify", response_model=MembershipSubscriptionResponse, operation_id="verifyMyMembershipCheckout")
async def verify_membership_checkout(
    checkout_id: UUID,
    payload: MembershipCheckoutVerification,
    session: SessionDep,
    current_user: CurrentUserDep,
    provider: PaymentProviderDep,
) -> MembershipSubscriptionResponse:
    result = await session.execute(
        text(
            "SELECT c.id,c.subscription_id,c.provider,c.provider_order_id,c.amount_minor,c.currency,c.status,"
            "s.plan_id,p.period_days,p.entitlements FROM membership_checkout_orders c "
            "JOIN membership_subscriptions s ON s.id=c.subscription_id "
            "JOIN membership_plans p ON p.id=s.plan_id WHERE c.id=:id AND c.user_id=:uid FOR UPDATE OF c,s"
        ),
        {"id": checkout_id, "uid": current_user.id},
    )
    row = result.mappings().one_or_none()
    if row is None:
        raise ApiError(status_code=404, code="MEMBERSHIP_CHECKOUT_NOT_FOUND", message="Membership checkout not found.")
    if row["status"] == "paid":
        subscription = await _load_subscription(session, current_user.id, row["subscription_id"])
        assert subscription is not None
        return subscription
    if row["provider"] != provider.name:
        raise ApiError(status_code=409, code="PAYMENT_PROVIDER_MISMATCH", message="Membership checkout belongs to another provider.")
    if not provider.verify_checkout_signature(
        order_id=str(row["provider_order_id"]),
        payment_id=payload.provider_payment_id,
        signature=payload.provider_signature,
    ):
        raise ApiError(status_code=400, code="PAYMENT_SIGNATURE_INVALID", message="Membership checkout signature is invalid.")
    try:
        payment = await provider.fetch_payment(payload.provider_payment_id)
    except PaymentProviderError as exc:
        raise provider_error(exc) from exc
    if payment.status != "captured" or payment.order_id != str(row["provider_order_id"]):
        raise ApiError(status_code=409, code="MEMBERSHIP_PAYMENT_NOT_CAPTURED", message="Membership payment is not a captured payment for this order.")
    if payment.amount_minor != int(row["amount_minor"]) or payment.currency != str(row["currency"]):
        raise ApiError(status_code=409, code="MEMBERSHIP_PAYMENT_MISMATCH", message="Captured membership payment does not match the checkout.")
    now = datetime.now(UTC)
    period_end = now + timedelta(days=int(row["period_days"]))
    await session.execute(
        text("UPDATE membership_checkout_orders SET status='paid',provider_payment_id=:pid,paid_at=:now,updated_at=:now WHERE id=:id"),
        {"id": checkout_id, "pid": payment.id, "now": now},
    )
    await session.execute(
        text("UPDATE membership_subscriptions SET state='active',starts_at=:now,current_period_end=:end,updated_at=:now WHERE id=:id"),
        {"id": row["subscription_id"], "now": now, "end": period_end},
    )
    entitlements = row["entitlements"] if isinstance(row["entitlements"], dict) else {}
    for code, value in entitlements.items():
        await session.execute(
            text(
                "INSERT INTO membership_subscription_entitlements "
                "(subscription_id,entitlement_code,entitlement_value) VALUES (:sid,:code,CAST(:value AS jsonb)) "
                "ON CONFLICT (subscription_id,entitlement_code) DO NOTHING"
            ),
            {"sid": row["subscription_id"], "code": str(code), "value": json.dumps(value, separators=(",", ":"), sort_keys=True)},
        )
    await append_audit_record(
        session,
        actor_user_id=current_user.id,
        subject_user_id=current_user.id,
        action="membership.activated",
        target_type="membership_subscription",
        target_id=row["subscription_id"],
        metadata={"period_end": period_end.isoformat()},
    )
    await session.commit()
    subscription = await _load_subscription(session, current_user.id, row["subscription_id"])
    assert subscription is not None
    return subscription


@me_router.post("/cancel-at-period-end", response_model=MembershipSubscriptionResponse, operation_id="cancelMyMembershipAtPeriodEnd")
async def cancel_membership(session: SessionDep, current_user: CurrentUserDep) -> MembershipSubscriptionResponse:
    updated = await session.execute(
        text("UPDATE membership_subscriptions SET state='cancel_at_period_end',cancelled_at=now(),updated_at=now() WHERE user_id=:uid AND state='active' RETURNING id"),
        {"uid": current_user.id},
    )
    subscription_id = updated.scalar_one_or_none()
    if subscription_id is None:
        raise ApiError(status_code=409, code="MEMBERSHIP_NOT_ACTIVE", message="No active membership can be cancelled.")
    await session.commit()
    subscription = await _load_subscription(session, current_user.id, subscription_id)
    assert subscription is not None
    return subscription


async def _load_collection(session: SessionDep, collection_id: UUID, owner_user_id: UUID) -> CollectionResponse:
    result = await session.execute(
        text("SELECT id,name,description,created_at,updated_at FROM traveller_collections WHERE id=:id AND owner_user_id=:uid"),
        {"id": collection_id, "uid": owner_user_id},
    )
    row = result.mappings().one_or_none()
    if row is None:
        raise ApiError(status_code=404, code="COLLECTION_NOT_FOUND", message="Collection not found.")
    items_result = await session.execute(
        text("SELECT id,resource_type,resource_id,note,created_at FROM traveller_collection_items WHERE collection_id=:id ORDER BY created_at DESC,id DESC"),
        {"id": collection_id},
    )
    return CollectionResponse.model_validate({**dict(row), "items": [CollectionItemResponse.model_validate(dict(item)) for item in items_result.mappings().all()]})


@retention_router.post("/collections", response_model=CollectionResponse, status_code=201, operation_id="createMyCollection")
async def create_collection(payload: CollectionCreate, session: SessionDep, current_user: CurrentUserDep) -> CollectionResponse:
    collection_id = uuid4()
    await session.execute(
        text("INSERT INTO traveller_collections (id,owner_user_id,name,description) VALUES (:id,:uid,:name,:description)"),
        {"id": collection_id, "uid": current_user.id, "name": payload.name, "description": payload.description},
    )
    await session.commit()
    return await _load_collection(session, collection_id, current_user.id)


@retention_router.get("/collections", response_model=list[CollectionResponse], operation_id="listMyCollections")
async def list_collections(session: SessionDep, current_user: CurrentUserDep) -> list[CollectionResponse]:
    result = await session.execute(
        text("SELECT id FROM traveller_collections WHERE owner_user_id=:uid ORDER BY updated_at DESC,id DESC LIMIT 100"),
        {"uid": current_user.id},
    )
    return [await _load_collection(session, row[0], current_user.id) for row in result.all()]


@retention_router.post("/collections/{collection_id}/items", response_model=CollectionResponse, operation_id="addMyCollectionItem")
async def add_collection_item(
    collection_id: UUID,
    payload: CollectionItemCreate,
    session: SessionDep,
    current_user: CurrentUserDep,
) -> CollectionResponse:
    await _load_collection(session, collection_id, current_user.id)
    try:
        await session.execute(
            text("INSERT INTO traveller_collection_items (id,collection_id,resource_type,resource_id,note) VALUES (:id,:collection_id,:resource_type,:resource_id,:note)"),
            {"id": uuid4(), "collection_id": collection_id, "resource_type": payload.resource_type, "resource_id": payload.resource_id, "note": payload.note},
        )
    except IntegrityError as exc:
        await session.rollback()
        raise ApiError(status_code=409, code="COLLECTION_ITEM_EXISTS", message="Resource is already saved in this collection.") from exc
    await session.execute(text("UPDATE traveller_collections SET updated_at=now() WHERE id=:id"), {"id": collection_id})
    await session.commit()
    return await _load_collection(session, collection_id, current_user.id)


@retention_router.delete("/collections/{collection_id}/items/{item_id}", status_code=204, operation_id="removeMyCollectionItem")
async def remove_collection_item(
    collection_id: UUID, item_id: UUID, session: SessionDep, current_user: CurrentUserDep
) -> Response:
    await _load_collection(session, collection_id, current_user.id)
    await session.execute(text("DELETE FROM traveller_collection_items WHERE id=:item_id AND collection_id=:collection_id"), {"item_id": item_id, "collection_id": collection_id})
    await session.execute(text("UPDATE traveller_collections SET updated_at=now() WHERE id=:id"), {"id": collection_id})
    await session.commit()
    return Response(status_code=204)


@retention_router.post("/journal", response_model=JournalEntryResponse, status_code=201, operation_id="createMyJournalEntry")
async def create_journal_entry(payload: JournalEntryCreate, session: SessionDep, current_user: CurrentUserDep) -> JournalEntryResponse:
    if (payload.expense_minor is None) != (payload.currency is None):
        raise ApiError(status_code=422, code="JOURNAL_EXPENSE_INVALID", message="Expense amount and currency must be supplied together.")
    if payload.trip_id is not None:
        trip = await session.execute(text("SELECT 1 FROM journey_trips WHERE id=:id AND owner_user_id=:uid"), {"id": payload.trip_id, "uid": current_user.id})
        if trip.scalar_one_or_none() is None:
            raise ApiError(status_code=404, code="TRIP_NOT_FOUND", message="Trip not found.")
    entry_id = uuid4()
    await session.execute(
        text("INSERT INTO traveller_journal_entries (id,user_id,trip_id,title,body,visited_at,expense_minor,currency) VALUES (:id,:uid,:trip_id,:title,:body,:visited_at,:expense,:currency)"),
        {"id": entry_id, "uid": current_user.id, "trip_id": payload.trip_id, "title": payload.title, "body": payload.body, "visited_at": payload.visited_at, "expense": payload.expense_minor, "currency": payload.currency},
    )
    await session.commit()
    result = await session.execute(text("SELECT id,trip_id,title,body,visited_at,expense_minor,currency,created_at FROM traveller_journal_entries WHERE id=:id"), {"id": entry_id})
    return JournalEntryResponse.model_validate(dict(result.mappings().one()))


@retention_router.get("/journal", response_model=list[JournalEntryResponse], operation_id="listMyJournalEntries")
async def list_journal_entries(session: SessionDep, current_user: CurrentUserDep) -> list[JournalEntryResponse]:
    result = await session.execute(
        text("SELECT id,trip_id,title,body,visited_at,expense_minor,currency,created_at FROM traveller_journal_entries WHERE user_id=:uid ORDER BY created_at DESC,id DESC LIMIT 200"),
        {"uid": current_user.id},
    )
    return [JournalEntryResponse.model_validate(dict(row)) for row in result.mappings().all()]


@retention_router.get("/summary", response_model=RetentionSummary, operation_id="getMyRetentionSummary")
async def retention_summary(session: SessionDep, current_user: CurrentUserDep) -> RetentionSummary:
    result = await session.execute(
        text(
            "SELECT "
            "EXISTS(SELECT 1 FROM membership_subscriptions WHERE user_id=:uid AND state IN ('active','cancel_at_period_end') AND current_period_end>now()) AS active_membership,"
            "(SELECT count(*) FROM traveller_collections WHERE owner_user_id=:uid) AS saved_collections,"
            "(SELECT count(*) FROM traveller_collection_items i JOIN traveller_collections c ON c.id=i.collection_id WHERE c.owner_user_id=:uid) AS saved_items,"
            "(SELECT count(*) FROM journey_trips WHERE owner_user_id=:uid AND state='active') AS active_trips,"
            "(SELECT count(*) FROM traveller_journal_entries WHERE user_id=:uid) AS journal_entries,"
            "(SELECT count(*) FROM reviews WHERE author_user_id=:uid) AS reviews_written,"
            "(SELECT count(*) FROM community_memberships WHERE user_id=:uid AND state='active') AS community_memberships"
        ),
        {"uid": current_user.id},
    )
    return RetentionSummary.model_validate(dict(result.mappings().one()))
