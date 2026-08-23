from __future__ import annotations

from datetime import date
from typing import Any, Mapping
from uuid import UUID

from sqlalchemy import text

from nomadgrid.identity.dependencies import SessionDep
from nomadgrid.shared.errors import ApiError


async def resolve_policy_pack(
    session: SessionDep,
    *,
    resource_type: str,
    latitude: float,
    longitude: float,
) -> Mapping[str, Any] | None:
    result = await session.execute(
        text(
            "SELECT j.id AS jurisdiction_id,j.code AS jurisdiction_code,p.id AS policy_pack_id,"
            "p.version,p.launch_supported,p.requires_license,p.license_kind,p.tax_bps,"
            "p.invoice_required,p.requirements FROM policy_jurisdictions j "
            "JOIN jurisdiction_policy_packs p ON p.jurisdiction_id=j.id "
            "WHERE j.state='active' AND p.state='approved' AND p.resource_type=:resource_type "
            "AND p.effective_at<=now() AND ST_Covers(j.bounds,ST_SetSRID(ST_MakePoint(:lon,:lat),4326)) "
            "ORDER BY ST_Area(j.bounds::geography) ASC,p.version DESC LIMIT 1"
        ),
        {"resource_type": resource_type, "lat": latitude, "lon": longitude},
    )
    return result.mappings().one_or_none()


async def require_resource_policy(
    session: SessionDep,
    *,
    resource_type: str,
    resource_id: UUID,
    latitude: float,
    longitude: float,
) -> Mapping[str, Any]:
    policy = await resolve_policy_pack(
        session,
        resource_type=resource_type,
        latitude=latitude,
        longitude=longitude,
    )
    if policy is None:
        raise ApiError(
            status_code=409,
            code="JURISDICTION_POLICY_UNAVAILABLE",
            message="No approved regional policy pack supports this resource location.",
        )
    if not bool(policy["launch_supported"]):
        raise ApiError(
            status_code=409,
            code="RESOURCE_TYPE_UNSUPPORTED_IN_JURISDICTION",
            message="This resource type is not supported for launch in the selected jurisdiction.",
        )
    if bool(policy["requires_license"]):
        evidence = await session.execute(
            text(
                "SELECT id,expires_on FROM resource_compliance_evidence "
                "WHERE jurisdiction_id=:jurisdiction_id AND resource_type=:resource_type "
                "AND resource_id=:resource_id AND state='approved' "
                "AND license_kind=:license_kind "
                "ORDER BY reviewed_at DESC NULLS LAST,created_at DESC LIMIT 1"
            ),
            {
                "jurisdiction_id": policy["jurisdiction_id"],
                "resource_type": resource_type,
                "resource_id": resource_id,
                "license_kind": policy["license_kind"],
            },
        )
        row = evidence.mappings().one_or_none()
        if row is None:
            raise ApiError(
                status_code=409,
                code="RESOURCE_LICENSE_REQUIRED",
                message="Approved jurisdiction-specific licence evidence is required before publication.",
            )
        expires_on = row["expires_on"]
        if expires_on is not None and expires_on < date.today():
            await session.execute(
                text(
                    "UPDATE resource_compliance_evidence SET state='expired',updated_at=now() "
                    "WHERE id=:id AND state='approved'"
                ),
                {"id": row["id"]},
            )
            raise ApiError(
                status_code=409,
                code="RESOURCE_LICENSE_EXPIRED",
                message="Jurisdiction-specific licence evidence has expired.",
            )
    return policy


async def resource_location(
    session: SessionDep,
    *,
    resource_type: str,
    resource_id: UUID,
) -> tuple[float, float]:
    if resource_type == "parking":
        query = (
            "SELECT ST_Y(p.location::geometry)::float8 AS lat,"
            "ST_X(p.location::geometry)::float8 AS lon FROM parking_listings l "
            "JOIN properties p ON p.id=l.property_id WHERE l.id=:id"
        )
    elif resource_type == "stay":
        query = (
            "SELECT ST_Y(p.location::geometry)::float8 AS lat,"
            "ST_X(p.location::geometry)::float8 AS lon FROM stay_listings s "
            "JOIN properties p ON p.id=s.property_id WHERE s.id=:id"
        )
    elif resource_type == "travel_program":
        query = (
            "SELECT ST_Y(primary_location::geometry)::float8 AS lat,"
            "ST_X(primary_location::geometry)::float8 AS lon FROM travel_programs WHERE id=:id"
        )
    else:
        raise ApiError(status_code=422, code="POLICY_RESOURCE_TYPE_INVALID", message="Invalid resource type.")
    result = await session.execute(text(query), {"id": resource_id})
    row = result.mappings().one_or_none()
    if row is None:
        raise ApiError(status_code=404, code="POLICY_RESOURCE_NOT_FOUND", message="Resource not found.")
    return float(row["lat"]), float(row["lon"])


async def require_resource_policy_by_id(
    session: SessionDep,
    *,
    resource_type: str,
    resource_id: UUID,
) -> Mapping[str, Any]:
    latitude, longitude = await resource_location(
        session,
        resource_type=resource_type,
        resource_id=resource_id,
    )
    return await require_resource_policy(
        session,
        resource_type=resource_type,
        resource_id=resource_id,
        latitude=latitude,
        longitude=longitude,
    )
