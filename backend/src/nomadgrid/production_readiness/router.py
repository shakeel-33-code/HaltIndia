from __future__ import annotations

import hashlib
from datetime import UTC, datetime
from uuid import UUID, uuid4

from fastapi import APIRouter
from pydantic import BaseModel, Field
from sqlalchemy import text

from nomadgrid.identity.dependencies import CurrentUserDep, SessionDep
from nomadgrid.identity.types import UserRole
from nomadgrid.shared.config import get_settings
from nomadgrid.shared.errors import ApiError

router = APIRouter(prefix="/v1/admin/production-readiness", tags=["admin-production-readiness"])
KINDS = ("identity", "routing", "payments", "storage", "observability")

class IntegrationAttestationCreate(BaseModel):
    environment: str = Field(min_length=2,max_length=40)
    integration_kind: str = Field(pattern="^(identity|routing|payments|storage|observability)$")
    provider_name: str = Field(min_length=2,max_length=120)
    state: str = Field(pattern="^(configured|verified|failed|expired)$")
    config_fingerprint: str = Field(min_length=8,max_length=240)
    evidence_ref: str = Field(min_length=3,max_length=240)
    notes: str | None = Field(default=None,max_length=1000)
    expires_at: datetime | None = None

class IntegrationAttestationResponse(BaseModel):
    id: UUID
    environment: str
    integration_kind: str
    provider_name: str
    state: str
    config_fingerprint: str
    evidence_ref: str
    notes: str | None
    verified_at: datetime
    expires_at: datetime | None

class ReadinessSnapshot(BaseModel):
    id: UUID
    environment: str
    identity_ready: bool
    routing_ready: bool
    payments_ready: bool
    storage_ready: bool
    observability_ready: bool
    active_corridors: int
    active_policy_jurisdictions: int
    reviewed_policy_packs: int
    open_critical_operation_items: int
    open_critical_safety_incidents: int
    running_field_pilots: int
    production_ready: bool
    blockers: list[str]
    created_at: datetime


def _require_admin(user: CurrentUserDep) -> None:
    if UserRole.ADMIN not in user.roles:
        raise ApiError(status_code=403,code="ADMIN_ROLE_REQUIRED",message="Administrator role required.")

@router.post("/attestations",response_model=IntegrationAttestationResponse,status_code=201)
async def record_attestation(payload: IntegrationAttestationCreate, session: SessionDep, current_user: CurrentUserDep) -> IntegrationAttestationResponse:
    _require_admin(current_user)
    if payload.expires_at and payload.expires_at <= datetime.now(UTC):
        raise ApiError(status_code=422,code="PRODUCTION_ATTESTATION_EXPIRY_INVALID",message="Expiry must be in the future.")
    digest = hashlib.sha256(payload.config_fingerprint.encode()).hexdigest()
    attestation_id = uuid4()
    result = await session.execute(text("INSERT INTO production_integration_attestations (id,environment,integration_kind,provider_name,state,config_fingerprint,evidence_ref,notes,verified_by_user_id,expires_at) VALUES (:id,:env,:kind,:provider,:state,:fingerprint,:ref,:notes,:uid,:expires) RETURNING id,environment,integration_kind,provider_name,state,config_fingerprint,evidence_ref,notes,verified_at,expires_at"),{"id":attestation_id,"env":payload.environment,"kind":payload.integration_kind,"provider":payload.provider_name,"state":payload.state,"fingerprint":digest,"ref":payload.evidence_ref,"notes":payload.notes,"uid":current_user.id,"expires":payload.expires_at})
    await session.commit()
    return IntegrationAttestationResponse.model_validate(dict(result.mappings().one()))

@router.get("/attestations",response_model=list[IntegrationAttestationResponse])
async def list_attestations(session: SessionDep,current_user: CurrentUserDep) -> list[IntegrationAttestationResponse]:
    _require_admin(current_user)
    result = await session.execute(text("SELECT DISTINCT ON (environment,integration_kind) id,environment,integration_kind,provider_name,state,config_fingerprint,evidence_ref,notes,verified_at,expires_at FROM production_integration_attestations ORDER BY environment,integration_kind,verified_at DESC,id DESC"))
    return [IntegrationAttestationResponse.model_validate(dict(row)) for row in result.mappings().all()]

@router.post("/snapshots",response_model=ReadinessSnapshot,status_code=201)
async def create_snapshot(session: SessionDep,current_user: CurrentUserDep) -> ReadinessSnapshot:
    _require_admin(current_user)
    env = get_settings().environment
    latest = await session.execute(text("SELECT DISTINCT ON (integration_kind) integration_kind,state,expires_at FROM production_integration_attestations WHERE environment=:env ORDER BY integration_kind,verified_at DESC,id DESC"),{"env":env})
    states = {str(r["integration_kind"]):(str(r["state"]),r["expires_at"]) for r in latest.mappings().all()}
    now = datetime.now(UTC)
    ready: dict[str,bool] = {}
    blockers: list[str] = []
    for kind in KINDS:
        state, expires = states.get(kind,("missing",None))
        value = state == "verified" and (expires is None or expires > now)
        ready[kind] = value
        if not value:
            blockers.append(f"{kind}_integration_not_verified")
    active_corridors = int((await session.execute(text("SELECT count(*)::int FROM pilot_corridors WHERE state='active'"))).scalar_one())
    jurisdictions = int((await session.execute(text("SELECT count(*)::int FROM policy_jurisdictions WHERE state='active'"))).scalar_one())
    packs = int((await session.execute(text("SELECT count(*)::int FROM jurisdiction_policy_packs WHERE state='approved' AND legal_review_ref IS NOT NULL"))).scalar_one())
    op_critical = int((await session.execute(text("SELECT count(*)::int FROM operation_work_items WHERE state IN ('open','in_progress') AND severity='critical'"))).scalar_one())
    safety_critical = int((await session.execute(text("SELECT count(*)::int FROM safety_incidents WHERE state IN ('open','acknowledged','escalated') AND severity='critical'"))).scalar_one())
    running_pilots = int((await session.execute(text("SELECT count(*)::int FROM field_pilot_plans WHERE state='running'"))).scalar_one())
    if active_corridors == 0: blockers.append("no_active_corridor")
    if jurisdictions == 0 or packs == 0: blockers.append("regional_policy_not_ready")
    if op_critical: blockers.append("critical_operations_work_open")
    if safety_critical: blockers.append("critical_safety_incidents_open")
    production_ready = not blockers
    snapshot_id = uuid4()
    result = await session.execute(text("INSERT INTO production_readiness_snapshots (id,environment,identity_ready,routing_ready,payments_ready,storage_ready,observability_ready,active_corridors,active_policy_jurisdictions,reviewed_policy_packs,open_critical_operation_items,open_critical_safety_incidents,running_field_pilots,production_ready,blockers,created_by_user_id) VALUES (:id,:env,:identity,:routing,:payments,:storage,:observability,:corridors,:jurisdictions,:packs,:ops,:safety,:pilots,:ready,:blockers,:uid) RETURNING *"),{"id":snapshot_id,"env":env,"identity":ready["identity"],"routing":ready["routing"],"payments":ready["payments"],"storage":ready["storage"],"observability":ready["observability"],"corridors":active_corridors,"jurisdictions":jurisdictions,"packs":packs,"ops":op_critical,"safety":safety_critical,"pilots":running_pilots,"ready":production_ready,"blockers":blockers,"uid":current_user.id})
    await session.commit()
    return ReadinessSnapshot.model_validate(dict(result.mappings().one()))

@router.get("/snapshots/latest",response_model=ReadinessSnapshot | None)
async def latest_snapshot(session: SessionDep,current_user: CurrentUserDep) -> ReadinessSnapshot | None:
    _require_admin(current_user)
    env = get_settings().environment
    result = await session.execute(text("SELECT * FROM production_readiness_snapshots WHERE environment=:env ORDER BY created_at DESC,id DESC LIMIT 1"),{"env":env})
    row = result.mappings().one_or_none()
    return ReadinessSnapshot.model_validate(dict(row)) if row else None
