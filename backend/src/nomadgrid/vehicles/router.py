from __future__ import annotations

from enum import StrEnum
from uuid import UUID, uuid4

from fastapi import APIRouter, Response, status
from pydantic import BaseModel, Field
from sqlalchemy import text

from nomadgrid.identity.dependencies import CurrentUserDep, SessionDep
from nomadgrid.shared.audit import append_audit_record
from nomadgrid.shared.errors import ApiError

router = APIRouter(prefix="/v1/me/vehicles", tags=["vehicles"])


class VehicleKind(StrEnum):
    MOTORCYCLE = "motorcycle"
    CAR = "car"
    SUV = "suv"
    VAN = "van"
    CAMPERVAN = "campervan"
    MOTORHOME = "motorhome"
    OTHER = "other"


class VehicleCreate(BaseModel):
    kind: VehicleKind
    nickname: str | None = Field(default=None, max_length=80)
    make: str | None = Field(default=None, max_length=80)
    model: str | None = Field(default=None, max_length=80)
    height_cm: int | None = Field(default=None, ge=50, le=600)
    width_cm: int | None = Field(default=None, ge=50, le=400)
    length_cm: int | None = Field(default=None, ge=100, le=3000)
    weight_kg: int | None = Field(default=None, ge=20, le=50000)
    registration_country: str | None = Field(default=None, min_length=2, max_length=2)
    registration_suffix: str | None = Field(default=None, min_length=1, max_length=4)


class VehicleUpdate(BaseModel):
    nickname: str | None = Field(default=None, max_length=80)
    make: str | None = Field(default=None, max_length=80)
    model: str | None = Field(default=None, max_length=80)
    height_cm: int | None = Field(default=None, ge=50, le=600)
    width_cm: int | None = Field(default=None, ge=50, le=400)
    length_cm: int | None = Field(default=None, ge=100, le=3000)
    weight_kg: int | None = Field(default=None, ge=20, le=50000)
    registration_country: str | None = Field(default=None, min_length=2, max_length=2)
    registration_suffix: str | None = Field(default=None, min_length=1, max_length=4)


class VehicleResponse(BaseModel):
    id: UUID
    kind: VehicleKind
    nickname: str | None
    make: str | None
    model: str | None
    height_cm: int | None
    width_cm: int | None
    length_cm: int | None
    weight_kg: int | None
    registration_country: str | None
    registration_suffix: str | None


def _vehicle_from_row(row: object) -> VehicleResponse:
    mapping = dict(row)  # type: ignore[arg-type]
    return VehicleResponse(**mapping)


@router.get("", response_model=list[VehicleResponse], operation_id="listMyVehicles")
async def list_vehicles(session: SessionDep, current_user: CurrentUserDep) -> list[VehicleResponse]:
    result = await session.execute(
        text(
            "SELECT id, kind, nickname, make, model, height_cm, width_cm, length_cm, "
            "weight_kg, registration_country, registration_suffix FROM vehicles "
            "WHERE user_id = :user_id AND status = 'active' ORDER BY created_at, id"
        ),
        {"user_id": current_user.id},
    )
    return [VehicleResponse(**dict(row)) for row in result.mappings().all()]


@router.post("", response_model=VehicleResponse, status_code=201, operation_id="createMyVehicle")
async def create_vehicle(
    payload: VehicleCreate,
    session: SessionDep,
    current_user: CurrentUserDep,
) -> VehicleResponse:
    vehicle_id = uuid4()
    values = payload.model_dump()
    await session.execute(
        text(
            "INSERT INTO vehicles "
            "(id, user_id, kind, nickname, make, model, height_cm, width_cm, length_cm, "
            "weight_kg, registration_country, registration_suffix, status) VALUES "
            "(:id, :user_id, :kind, :nickname, :make, :model, :height_cm, :width_cm, "
            ":length_cm, :weight_kg, :registration_country, :registration_suffix, 'active')"
        ),
        {"id": vehicle_id, "user_id": current_user.id, **values},
    )
    await append_audit_record(
        session,
        actor_user_id=current_user.id,
        subject_user_id=current_user.id,
        action="vehicle.created",
        target_type="vehicle",
        target_id=vehicle_id,
        metadata={"kind": payload.kind.value},
    )
    await session.commit()
    return await _load_vehicle(session, current_user.id, vehicle_id)


async def _load_vehicle(session: SessionDep, user_id: UUID, vehicle_id: UUID) -> VehicleResponse:
    result = await session.execute(
        text(
            "SELECT id, kind, nickname, make, model, height_cm, width_cm, length_cm, "
            "weight_kg, registration_country, registration_suffix FROM vehicles "
            "WHERE id = :id AND user_id = :user_id AND status = 'active'"
        ),
        {"id": vehicle_id, "user_id": user_id},
    )
    row = result.mappings().one_or_none()
    if row is None:
        raise ApiError(status_code=404, code="VEHICLE_NOT_FOUND", message="Vehicle not found.")
    return VehicleResponse(**dict(row))


@router.get("/{vehicle_id}", response_model=VehicleResponse, operation_id="getMyVehicle")
async def get_vehicle(
    vehicle_id: UUID,
    session: SessionDep,
    current_user: CurrentUserDep,
) -> VehicleResponse:
    return await _load_vehicle(session, current_user.id, vehicle_id)


@router.patch("/{vehicle_id}", response_model=VehicleResponse, operation_id="updateMyVehicle")
async def update_vehicle(
    vehicle_id: UUID,
    payload: VehicleUpdate,
    session: SessionDep,
    current_user: CurrentUserDep,
) -> VehicleResponse:
    await _load_vehicle(session, current_user.id, vehicle_id)
    values = payload.model_dump(exclude_unset=True)
    if values:
        assignments = ", ".join(f"{field} = :{field}" for field in values)
        params: dict[str, object] = {**values, "id": vehicle_id, "user_id": current_user.id}
        await session.execute(
            text(
                f"UPDATE vehicles SET {assignments}, updated_at = now() "
                "WHERE id = :id AND user_id = :user_id AND status = 'active'"
            ),
            params,
        )
        await append_audit_record(
            session,
            actor_user_id=current_user.id,
            subject_user_id=current_user.id,
            action="vehicle.updated",
            target_type="vehicle",
            target_id=vehicle_id,
            metadata={"fields": ",".join(sorted(values))},
        )
        await session.commit()
    return await _load_vehicle(session, current_user.id, vehicle_id)


@router.delete("/{vehicle_id}", status_code=status.HTTP_204_NO_CONTENT, operation_id="archiveMyVehicle")
async def archive_vehicle(
    vehicle_id: UUID,
    session: SessionDep,
    current_user: CurrentUserDep,
) -> Response:
    await _load_vehicle(session, current_user.id, vehicle_id)
    await session.execute(
        text(
            "UPDATE vehicles SET status = 'archived', updated_at = now() "
            "WHERE id = :id AND user_id = :user_id"
        ),
        {"id": vehicle_id, "user_id": current_user.id},
    )
    await append_audit_record(
        session,
        actor_user_id=current_user.id,
        subject_user_id=current_user.id,
        action="vehicle.archived",
        target_type="vehicle",
        target_id=vehicle_id,
    )
    await session.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
