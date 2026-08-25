from __future__ import annotations

from datetime import datetime
from uuid import UUID

from fastapi import APIRouter
from pydantic import BaseModel
from sqlalchemy import text

from nomadgrid.identity.dependencies import CurrentUserDep, SessionDep
from nomadgrid.identity.types import UserRole
from nomadgrid.shared.errors import ApiError

public_router = APIRouter(prefix="/v1/launch", tags=["launch"])
admin_router = APIRouter(prefix="/v1/admin/launch", tags=["admin-launch"])


class LaunchCapabilities(BaseModel):
    marketplace_domains: list[str]
    operational_domains: list[str]
    proof_required: list[str]


class CorridorLaunchReadiness(BaseModel):
    corridor_id: UUID
    code: str
    version: int
    name: str
    state: str
    missing_attestations: int
    latest_operational_snapshot_id: UUID | None
    operational_expansion_ready: bool | None
    latest_economic_snapshot_id: UUID | None
    economic_resource_type: str | None
    economics_ready: bool | None
    latest_health_snapshot_id: UUID | None
    health_state: str | None
    open_operation_items: int
    open_safety_incidents: int
    latest_decision: str | None
    latest_decision_at: datetime | None
    technically_configured: bool
    field_validated_for_expansion: bool
    blockers: list[str]


class LaunchReadinessResponse(BaseModel):
    corridors: list[CorridorLaunchReadiness]
    technically_configured_corridors: int
    field_validated_corridors: int


def _require_admin(user: CurrentUserDep) -> None:
    if UserRole.ADMIN not in user.roles:
        raise ApiError(status_code=403, code="ADMIN_ROLE_REQUIRED", message="Administrator role required.")


@public_router.get("/capabilities", response_model=LaunchCapabilities, operation_id="getLaunchCapabilities")
async def launch_capabilities() -> LaunchCapabilities:
    return LaunchCapabilities(
        marketplace_domains=[
            "verified parking",
            "inclusive stays",
            "route services",
            "journey intelligence",
            "community and safety intelligence",
            "travel programs",
            "traveller membership",
            "professional host operations",
        ],
        operational_domains=[
            "commercial and financial controls",
            "corridor evidence and unit economics",
            "regional policy and expansion",
            "multi-corridor operations",
            "check-in and incident response",
            "subscription billing",
        ],
        proof_required=[
            "real verified supply",
            "real traveller cohort",
            "real completed bookings and support cases",
            "passing operational evidence snapshot",
            "passing economic evidence snapshot",
            "reviewed regional policy",
            "explicit launch or expansion decision",
        ],
    )


@admin_router.get("/readiness", response_model=LaunchReadinessResponse, operation_id="getLaunchReadiness")
async def launch_readiness(
    session: SessionDep, current_user: CurrentUserDep
) -> LaunchReadinessResponse:
    _require_admin(current_user)
    corridor_rows = await session.execute(
        text("SELECT id,code,version,name,state FROM pilot_corridors WHERE state<>'retired' ORDER BY created_at,id")
    )
    results: list[CorridorLaunchReadiness] = []
    for corridor in corridor_rows.mappings().all():
        corridor_id = corridor["id"]
        missing = await session.execute(
            text(
                "SELECT count(*)::int FROM pilot_activation_attestations WHERE corridor_id=:c AND "
                "(state<>'approved' OR (expires_at IS NOT NULL AND expires_at<=now()))"
            ),
            {"c": corridor_id},
        )
        operational = await session.execute(
            text(
                "SELECT id,expansion_ready FROM pilot_evidence_snapshots WHERE corridor_id=:c "
                "ORDER BY created_at DESC,id DESC LIMIT 1"
            ),
            {"c": corridor_id},
        )
        operational_row = operational.mappings().one_or_none()
        economic = await session.execute(
            text(
                "SELECT id,resource_type,economics_ready FROM pilot_economic_snapshots WHERE corridor_id=:c "
                "ORDER BY created_at DESC,id DESC LIMIT 1"
            ),
            {"c": corridor_id},
        )
        economic_row = economic.mappings().one_or_none()
        health = await session.execute(
            text(
                "SELECT id,health_state FROM corridor_health_snapshots WHERE corridor_id=:c "
                "ORDER BY created_at DESC,id DESC LIMIT 1"
            ),
            {"c": corridor_id},
        )
        health_row = health.mappings().one_or_none()
        work_items = await session.execute(
            text(
                "SELECT count(*)::int FROM operation_work_items WHERE corridor_id=:c "
                "AND state IN ('open','in_progress')"
            ),
            {"c": corridor_id},
        )
        incidents = await session.execute(
            text(
                "SELECT count(*)::int FROM safety_incidents WHERE corridor_id=:c "
                "AND state IN ('open','acknowledged','escalated')"
            ),
            {"c": corridor_id},
        )
        decision = await session.execute(
            text(
                "SELECT decision,created_at FROM pilot_launch_decisions WHERE corridor_id=:c "
                "ORDER BY created_at DESC,id DESC LIMIT 1"
            ),
            {"c": corridor_id},
        )
        decision_row = decision.mappings().one_or_none()
        missing_count = int(missing.scalar_one())
        work_count = int(work_items.scalar_one())
        incident_count = int(incidents.scalar_one())
        operational_ready = bool(operational_row["expansion_ready"]) if operational_row else None
        economics_ready = bool(economic_row["economics_ready"]) if economic_row else None
        latest_decision = str(decision_row["decision"]) if decision_row else None
        technically_configured = corridor["state"] == "active" and missing_count == 0
        field_validated = (
            operational_ready is True
            and economics_ready is True
            and latest_decision == "expand"
            and work_count == 0
            and incident_count == 0
        )
        blockers: list[str] = []
        if corridor["state"] != "active":
            blockers.append("corridor_not_active")
        if missing_count:
            blockers.append("activation_attestations_incomplete")
        if operational_row is None:
            blockers.append("operational_evidence_missing")
        elif not operational_ready:
            blockers.append("operational_evidence_blocked")
        if economic_row is None:
            blockers.append("economic_evidence_missing")
        elif not economics_ready:
            blockers.append("economic_evidence_blocked")
        if health_row is None:
            blockers.append("health_snapshot_missing")
        elif health_row["health_state"] == "blocked":
            blockers.append("corridor_health_blocked")
        if work_count:
            blockers.append("operations_work_open")
        if incident_count:
            blockers.append("safety_incidents_open")
        if latest_decision != "expand":
            blockers.append("expansion_decision_missing")
        results.append(
            CorridorLaunchReadiness(
                corridor_id=corridor_id,
                code=str(corridor["code"]),
                version=int(corridor["version"]),
                name=str(corridor["name"]),
                state=str(corridor["state"]),
                missing_attestations=missing_count,
                latest_operational_snapshot_id=operational_row["id"] if operational_row else None,
                operational_expansion_ready=operational_ready,
                latest_economic_snapshot_id=economic_row["id"] if economic_row else None,
                economic_resource_type=str(economic_row["resource_type"]) if economic_row else None,
                economics_ready=economics_ready,
                latest_health_snapshot_id=health_row["id"] if health_row else None,
                health_state=str(health_row["health_state"]) if health_row else None,
                open_operation_items=work_count,
                open_safety_incidents=incident_count,
                latest_decision=latest_decision,
                latest_decision_at=decision_row["created_at"] if decision_row else None,
                technically_configured=technically_configured,
                field_validated_for_expansion=field_validated,
                blockers=blockers,
            )
        )
    return LaunchReadinessResponse(
        corridors=results,
        technically_configured_corridors=sum(item.technically_configured for item in results),
        field_validated_corridors=sum(item.field_validated_for_expansion for item in results),
    )
