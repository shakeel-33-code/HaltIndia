from __future__ import annotations

import json
from datetime import UTC, datetime
from typing import Any
from uuid import UUID, uuid4

from fastapi import APIRouter, Query
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from nomadgrid.activation.types import ActivationKind
from nomadgrid.identity.dependencies import CurrentUserDep, SessionDep
from nomadgrid.identity.types import UserRole
from nomadgrid.policy.service import resolve_policy_pack
from nomadgrid.policy.types import (
    ComplianceEvidenceCreate,
    ComplianceEvidenceResponse,
    ComplianceEvidenceReview,
    ExpansionPlanCreate,
    ExpansionPlanResponse,
    ExpansionReadinessResponse,
    JurisdictionActivate,
    JurisdictionCreate,
    JurisdictionResponse,
    PolicyPackApprove,
    PolicyPackCreate,
    PolicyPackResponse,
    PolicyResolutionResponse,
    PolicyResourceType,
)
from nomadgrid.shared.audit import append_audit_record
from nomadgrid.shared.errors import ApiError

public_router = APIRouter(prefix="/v1/policy", tags=["policy"])
admin_router = APIRouter(prefix="/v1/admin/policy", tags=["admin-policy"])


def _require_admin(current_user: CurrentUserDep) -> None:
    if UserRole.ADMIN not in current_user.roles:
        raise ApiError(status_code=403, code="ADMIN_ROLE_REQUIRED", message="Administrator role required.")


async def _load_jurisdiction(session: SessionDep, jurisdiction_id: UUID) -> JurisdictionResponse:
    row = (
        await session.execute(
            text(
                "SELECT id,code,name,country_code,region_code,state,legal_owner_user_id,legal_review_ref,"
                "created_by_user_id,reviewed_by_user_id,reviewed_at,created_at,updated_at,"
                "ST_YMin(bounds)::float8 AS min_latitude,ST_XMin(bounds)::float8 AS min_longitude,"
                "ST_YMax(bounds)::float8 AS max_latitude,ST_XMax(bounds)::float8 AS max_longitude "
                "FROM policy_jurisdictions WHERE id=:id"
            ),
            {"id": jurisdiction_id},
        )
    ).mappings().one_or_none()
    if row is None:
        raise ApiError(status_code=404, code="JURISDICTION_NOT_FOUND", message="Jurisdiction not found.")
    return JurisdictionResponse.model_validate(dict(row))


async def _load_pack(session: SessionDep, pack_id: UUID) -> PolicyPackResponse:
    row = (
        await session.execute(
            text("SELECT * FROM jurisdiction_policy_packs WHERE id=:id"), {"id": pack_id}
        )
    ).mappings().one_or_none()
    if row is None:
        raise ApiError(status_code=404, code="POLICY_PACK_NOT_FOUND", message="Policy pack not found.")
    return PolicyPackResponse.model_validate(dict(row))


async def _load_evidence(session: SessionDep, evidence_id: UUID) -> ComplianceEvidenceResponse:
    row = (
        await session.execute(
            text("SELECT * FROM resource_compliance_evidence WHERE id=:id"), {"id": evidence_id}
        )
    ).mappings().one_or_none()
    if row is None:
        raise ApiError(status_code=404, code="COMPLIANCE_EVIDENCE_NOT_FOUND", message="Compliance evidence not found.")
    return ComplianceEvidenceResponse.model_validate(dict(row))


async def _load_plan(session: SessionDep, plan_id: UUID) -> ExpansionPlanResponse:
    row = (
        await session.execute(
            text("SELECT * FROM corridor_expansion_plans WHERE id=:id"), {"id": plan_id}
        )
    ).mappings().one_or_none()
    if row is None:
        raise ApiError(status_code=404, code="EXPANSION_PLAN_NOT_FOUND", message="Expansion plan not found.")
    return ExpansionPlanResponse.model_validate(dict(row))


@public_router.get("/resolve", response_model=PolicyResolutionResponse, operation_id="resolveRegionalPolicy")
async def resolve_policy(
    session: SessionDep,
    resource_type: PolicyResourceType,
    latitude: float = Query(ge=-90, le=90),
    longitude: float = Query(ge=-180, le=180),
) -> PolicyResolutionResponse:
    row = await resolve_policy_pack(
        session,
        resource_type=resource_type.value,
        latitude=latitude,
        longitude=longitude,
    )
    if row is None:
        return PolicyResolutionResponse(
            supported=False,
            jurisdiction_id=None,
            jurisdiction_code=None,
            policy_pack_id=None,
            policy_version=None,
            resource_type=resource_type,
            requires_license=False,
            license_kind=None,
            tax_bps=0,
            invoice_required=False,
            requirements={},
            blockers=["jurisdiction_policy_unavailable"],
        )
    supported = bool(row["launch_supported"])
    return PolicyResolutionResponse(
        supported=supported,
        jurisdiction_id=row["jurisdiction_id"],
        jurisdiction_code=str(row["jurisdiction_code"]),
        policy_pack_id=row["policy_pack_id"],
        policy_version=int(row["version"]),
        resource_type=resource_type,
        requires_license=bool(row["requires_license"]),
        license_kind=row["license_kind"],
        tax_bps=int(row["tax_bps"]),
        invoice_required=bool(row["invoice_required"]),
        requirements=dict(row["requirements"] or {}),
        blockers=[] if supported else ["resource_type_unsupported"],
    )


@admin_router.post("/jurisdictions", response_model=JurisdictionResponse, status_code=201, operation_id="createPolicyJurisdiction")
async def create_jurisdiction(
    payload: JurisdictionCreate,
    session: SessionDep,
    current_user: CurrentUserDep,
) -> JurisdictionResponse:
    _require_admin(current_user)
    jurisdiction_id = uuid4()
    try:
        await session.execute(
            text(
                "INSERT INTO policy_jurisdictions "
                "(id,code,name,country_code,region_code,bounds,legal_owner_user_id,legal_review_ref,created_by_user_id) "
                "VALUES (:id,:code,:name,:country_code,:region_code,"
                "ST_MakeEnvelope(:min_lon,:min_lat,:max_lon,:max_lat,4326),"
                ":legal_owner_user_id,:legal_review_ref,:uid)"
            ),
            {
                "id": jurisdiction_id,
                "code": payload.code,
                "name": payload.name,
                "country_code": payload.country_code,
                "region_code": payload.region_code,
                "min_lat": payload.min_latitude,
                "min_lon": payload.min_longitude,
                "max_lat": payload.max_latitude,
                "max_lon": payload.max_longitude,
                "legal_owner_user_id": payload.legal_owner_user_id,
                "legal_review_ref": payload.legal_review_ref,
                "uid": current_user.id,
            },
        )
        await append_audit_record(
            session,
            actor_user_id=current_user.id,
            subject_user_id=current_user.id,
            action="policy.jurisdiction_created",
            target_type="policy_jurisdiction",
            target_id=jurisdiction_id,
            metadata={"code": payload.code, "country_code": payload.country_code},
        )
        await session.commit()
    except IntegrityError:
        await session.rollback()
        raise ApiError(status_code=409, code="JURISDICTION_CODE_EXISTS", message="Jurisdiction code already exists.") from None
    return await _load_jurisdiction(session, jurisdiction_id)


@admin_router.get("/jurisdictions", response_model=list[JurisdictionResponse], operation_id="listPolicyJurisdictions")
async def list_jurisdictions(session: SessionDep, current_user: CurrentUserDep) -> list[JurisdictionResponse]:
    _require_admin(current_user)
    rows = await session.execute(text("SELECT id FROM policy_jurisdictions ORDER BY created_at DESC,id DESC"))
    return [await _load_jurisdiction(session, row[0]) for row in rows.all()]


@admin_router.post("/jurisdictions/{jurisdiction_id}/activate", response_model=JurisdictionResponse, operation_id="activatePolicyJurisdiction")
async def activate_jurisdiction(
    jurisdiction_id: UUID,
    payload: JurisdictionActivate,
    session: SessionDep,
    current_user: CurrentUserDep,
) -> JurisdictionResponse:
    _require_admin(current_user)
    jurisdiction = await _load_jurisdiction(session, jurisdiction_id)
    if jurisdiction.state.value == "retired":
        raise ApiError(status_code=409, code="JURISDICTION_RETIRED", message="Retired jurisdictions cannot be activated.")
    owner = await session.execute(text("SELECT id FROM users WHERE id=:id"), {"id": payload.legal_owner_user_id})
    if owner.scalar_one_or_none() is None:
        raise ApiError(status_code=404, code="LEGAL_OWNER_NOT_FOUND", message="Legal-change owner not found.")
    await session.execute(
        text(
            "UPDATE policy_jurisdictions SET state='active',legal_review_ref=:ref,"
            "legal_owner_user_id=:owner,reviewed_by_user_id=:uid,reviewed_at=now(),updated_at=now() WHERE id=:id"
        ),
        {"ref": payload.legal_review_ref, "owner": payload.legal_owner_user_id, "uid": current_user.id, "id": jurisdiction_id},
    )
    await append_audit_record(
        session,
        actor_user_id=current_user.id,
        subject_user_id=current_user.id,
        action="policy.jurisdiction_activated",
        target_type="policy_jurisdiction",
        target_id=jurisdiction_id,
        metadata={"legal_review_ref": payload.legal_review_ref},
    )
    await session.commit()
    return await _load_jurisdiction(session, jurisdiction_id)


@admin_router.post("/jurisdictions/{jurisdiction_id}/packs", response_model=PolicyPackResponse, status_code=201, operation_id="createJurisdictionPolicyPack")
async def create_pack(
    jurisdiction_id: UUID,
    payload: PolicyPackCreate,
    session: SessionDep,
    current_user: CurrentUserDep,
) -> PolicyPackResponse:
    _require_admin(current_user)
    jurisdiction = await _load_jurisdiction(session, jurisdiction_id)
    if jurisdiction.state.value == "retired":
        raise ApiError(status_code=409, code="JURISDICTION_RETIRED", message="Retired jurisdictions cannot receive policy packs.")
    pack_id = uuid4()
    try:
        await session.execute(
            text(
                "INSERT INTO jurisdiction_policy_packs "
                "(id,jurisdiction_id,resource_type,version,launch_supported,requires_license,license_kind,"
                "tax_bps,invoice_required,requirements,effective_at,created_by_user_id) VALUES "
                "(:id,:jurisdiction_id,:resource_type,:version,:launch_supported,:requires_license,:license_kind,"
                ":tax_bps,:invoice_required,CAST(:requirements AS jsonb),COALESCE(:effective_at,now()),:uid)"
            ),
            {
                "id": pack_id,
                "jurisdiction_id": jurisdiction_id,
                "resource_type": payload.resource_type.value,
                "version": payload.version,
                "launch_supported": payload.launch_supported,
                "requires_license": payload.requires_license,
                "license_kind": payload.license_kind,
                "tax_bps": payload.tax_bps,
                "invoice_required": payload.invoice_required,
                "requirements": json.dumps(payload.requirements, separators=(",", ":"), sort_keys=True),
                "effective_at": payload.effective_at,
                "uid": current_user.id,
            },
        )
        await session.commit()
    except IntegrityError:
        await session.rollback()
        raise ApiError(status_code=409, code="POLICY_PACK_VERSION_EXISTS", message="Policy-pack version already exists.") from None
    return await _load_pack(session, pack_id)


@admin_router.get("/jurisdictions/{jurisdiction_id}/packs", response_model=list[PolicyPackResponse], operation_id="listJurisdictionPolicyPacks")
async def list_packs(
    jurisdiction_id: UUID,
    session: SessionDep,
    current_user: CurrentUserDep,
) -> list[PolicyPackResponse]:
    _require_admin(current_user)
    await _load_jurisdiction(session, jurisdiction_id)
    rows = await session.execute(
        text("SELECT id FROM jurisdiction_policy_packs WHERE jurisdiction_id=:id ORDER BY resource_type,version DESC"),
        {"id": jurisdiction_id},
    )
    return [await _load_pack(session, row[0]) for row in rows.all()]


@admin_router.post("/packs/{pack_id}/approve", response_model=PolicyPackResponse, operation_id="approveJurisdictionPolicyPack")
async def approve_pack(
    pack_id: UUID,
    payload: PolicyPackApprove,
    session: SessionDep,
    current_user: CurrentUserDep,
) -> PolicyPackResponse:
    _require_admin(current_user)
    pack = await _load_pack(session, pack_id)
    jurisdiction = await _load_jurisdiction(session, pack.jurisdiction_id)
    if jurisdiction.state.value != "active":
        raise ApiError(status_code=409, code="JURISDICTION_NOT_ACTIVE", message="Jurisdiction must be active before policy approval.")
    if pack.state.value != "draft":
        raise ApiError(status_code=409, code="POLICY_PACK_STATE_CONFLICT", message="Only draft policy packs may be approved.")
    await session.execute(
        text(
            "UPDATE jurisdiction_policy_packs SET state='retired',updated_at=now() "
            "WHERE jurisdiction_id=:jid AND resource_type=:resource_type AND state='approved'"
        ),
        {"jid": pack.jurisdiction_id, "resource_type": pack.resource_type.value},
    )
    await session.execute(
        text(
            "UPDATE jurisdiction_policy_packs SET state='approved',legal_review_ref=:ref,"
            "reviewed_by_user_id=:uid,reviewed_at=now(),updated_at=now() WHERE id=:id"
        ),
        {"ref": payload.legal_review_ref, "uid": current_user.id, "id": pack_id},
    )
    await append_audit_record(
        session,
        actor_user_id=current_user.id,
        subject_user_id=current_user.id,
        action="policy.pack_approved",
        target_type="jurisdiction_policy_pack",
        target_id=pack_id,
        metadata={"jurisdiction_id": str(pack.jurisdiction_id), "resource_type": pack.resource_type.value, "version": pack.version},
    )
    await session.commit()
    return await _load_pack(session, pack_id)


@admin_router.post("/jurisdictions/{jurisdiction_id}/compliance", response_model=ComplianceEvidenceResponse, status_code=201, operation_id="submitResourceComplianceEvidence")
async def submit_compliance_evidence(
    jurisdiction_id: UUID,
    payload: ComplianceEvidenceCreate,
    session: SessionDep,
    current_user: CurrentUserDep,
) -> ComplianceEvidenceResponse:
    _require_admin(current_user)
    await _load_jurisdiction(session, jurisdiction_id)
    evidence_id = uuid4()
    await session.execute(
        text(
            "INSERT INTO resource_compliance_evidence "
            "(id,jurisdiction_id,resource_type,resource_id,evidence_type,license_kind,license_reference,"
            "evidence_ref,issued_on,expires_on,submitted_by_user_id) VALUES "
            "(:id,:jurisdiction_id,:resource_type,:resource_id,:evidence_type,:license_kind,:license_reference,"
            ":evidence_ref,:issued_on,:expires_on,:uid)"
        ),
        {"id": evidence_id, "jurisdiction_id": jurisdiction_id, "uid": current_user.id, **payload.model_dump(mode="json")},
    )
    await session.commit()
    return await _load_evidence(session, evidence_id)


@admin_router.post("/compliance/{evidence_id}/review", response_model=ComplianceEvidenceResponse, operation_id="reviewResourceComplianceEvidence")
async def review_compliance_evidence(
    evidence_id: UUID,
    payload: ComplianceEvidenceReview,
    session: SessionDep,
    current_user: CurrentUserDep,
) -> ComplianceEvidenceResponse:
    _require_admin(current_user)
    evidence = await _load_evidence(session, evidence_id)
    if evidence.state.value != "pending":
        raise ApiError(status_code=409, code="COMPLIANCE_REVIEW_STATE_CONFLICT", message="Only pending evidence may be reviewed.")
    state = "approved" if payload.approve else "rejected"
    await session.execute(
        text(
            "UPDATE resource_compliance_evidence SET state=:state,reviewed_by_user_id=:uid,"
            "reviewed_at=now(),rejection_reason=:reason,updated_at=now() WHERE id=:id"
        ),
        {"state": state, "uid": current_user.id, "reason": payload.reason, "id": evidence_id},
    )
    await append_audit_record(
        session,
        actor_user_id=current_user.id,
        subject_user_id=current_user.id,
        action=f"policy.compliance_{state}",
        target_type="resource_compliance_evidence",
        target_id=evidence_id,
        metadata={"resource_type": evidence.resource_type.value, "resource_id": str(evidence.resource_id)},
    )
    await session.commit()
    return await _load_evidence(session, evidence_id)


@admin_router.get("/jurisdictions/{jurisdiction_id}/compliance", response_model=list[ComplianceEvidenceResponse], operation_id="listResourceComplianceEvidence")
async def list_compliance_evidence(
    jurisdiction_id: UUID,
    session: SessionDep,
    current_user: CurrentUserDep,
    resource_type: PolicyResourceType | None = None,
) -> list[ComplianceEvidenceResponse]:
    _require_admin(current_user)
    await _load_jurisdiction(session, jurisdiction_id)
    predicate = " AND resource_type=:resource_type" if resource_type is not None else ""
    params: dict[str, Any] = {"jid": jurisdiction_id}
    if resource_type is not None:
        params["resource_type"] = resource_type.value
    rows = await session.execute(
        text(
            "SELECT id FROM resource_compliance_evidence WHERE jurisdiction_id=:jid" + predicate +
            " ORDER BY created_at DESC,id DESC LIMIT 250"
        ),
        params,
    )
    return [await _load_evidence(session, row[0]) for row in rows.all()]


async def _readiness(session: SessionDep, plan: ExpansionPlanResponse) -> list[str]:
    blockers: list[str] = []
    jurisdiction = await _load_jurisdiction(session, plan.target_jurisdiction_id)
    if jurisdiction.state.value != "active":
        blockers.append("target_jurisdiction_not_active")
    coverage = await session.execute(
        text(
            "SELECT ST_Covers(bounds,ST_MakeEnvelope(:min_lon,:min_lat,:max_lon,:max_lat,4326)) "
            "FROM policy_jurisdictions WHERE id=:id"
        ),
        {
            "id": plan.target_jurisdiction_id,
            "min_lat": plan.min_latitude,
            "min_lon": plan.min_longitude,
            "max_lat": plan.max_latitude,
            "max_lon": plan.max_longitude,
        },
    )
    if not bool(coverage.scalar_one()):
        blockers.append("target_corridor_outside_jurisdiction")
    operational = (
        await session.execute(
            text("SELECT corridor_id,expansion_ready FROM pilot_evidence_snapshots WHERE id=:id"),
            {"id": plan.operational_snapshot_id},
        )
    ).mappings().one_or_none()
    if operational is None or operational["corridor_id"] != plan.source_corridor_id or not bool(operational["expansion_ready"]):
        blockers.append("operational_evidence_not_ready")
    economic = (
        await session.execute(
            text("SELECT corridor_id,economics_ready FROM pilot_economic_snapshots WHERE id=:id"),
            {"id": plan.economic_snapshot_id},
        )
    ).mappings().one_or_none()
    if economic is None or economic["corridor_id"] != plan.source_corridor_id or not bool(economic["economics_ready"]):
        blockers.append("economic_evidence_not_ready")
    for resource_type in plan.required_resource_types:
        supported = await session.execute(
            text(
                "SELECT EXISTS(SELECT 1 FROM jurisdiction_policy_packs WHERE jurisdiction_id=:jid "
                "AND resource_type=:resource_type AND state='approved' AND launch_supported=true "
                "AND effective_at<=now())"
            ),
            {"jid": plan.target_jurisdiction_id, "resource_type": resource_type.value},
        )
        if not bool(supported.scalar_one()):
            blockers.append(f"policy_pack_not_ready:{resource_type.value}")
    return blockers


@admin_router.post("/expansions", response_model=ExpansionPlanResponse, status_code=201, operation_id="createCorridorExpansionPlan")
async def create_expansion_plan(
    payload: ExpansionPlanCreate,
    session: SessionDep,
    current_user: CurrentUserDep,
) -> ExpansionPlanResponse:
    _require_admin(current_user)
    await _load_jurisdiction(session, payload.target_jurisdiction_id)
    source = await session.execute(text("SELECT id FROM pilot_corridors WHERE id=:id"), {"id": payload.source_corridor_id})
    if source.scalar_one_or_none() is None:
        raise ApiError(status_code=404, code="SOURCE_CORRIDOR_NOT_FOUND", message="Source corridor not found.")
    plan_id = uuid4()
    try:
        await session.execute(
            text(
                "INSERT INTO corridor_expansion_plans "
                "(id,source_corridor_id,target_jurisdiction_id,target_code,target_version,target_name,"
                "acquisition_cohort,min_latitude,min_longitude,max_latitude,max_longitude,required_resource_types,"
                "operational_snapshot_id,economic_snapshot_id,compliance_review_ref,created_by_user_id) VALUES "
                "(:id,:source_corridor_id,:target_jurisdiction_id,:target_code,:target_version,:target_name,"
                ":acquisition_cohort,:min_latitude,:min_longitude,:max_latitude,:max_longitude,:required_resource_types,"
                ":operational_snapshot_id,:economic_snapshot_id,:compliance_review_ref,:uid)"
            ),
            {
                "id": plan_id,
                "uid": current_user.id,
                **payload.model_dump(mode="json", exclude={"required_resource_types"}),
                "required_resource_types": [item.value for item in payload.required_resource_types],
            },
        )
        await session.commit()
    except IntegrityError:
        await session.rollback()
        raise ApiError(status_code=409, code="EXPANSION_TARGET_VERSION_EXISTS", message="Target corridor code/version already has an expansion plan.") from None
    return await _load_plan(session, plan_id)


@admin_router.get("/expansions", response_model=list[ExpansionPlanResponse], operation_id="listCorridorExpansionPlans")
async def list_expansion_plans(session: SessionDep, current_user: CurrentUserDep) -> list[ExpansionPlanResponse]:
    _require_admin(current_user)
    rows = await session.execute(text("SELECT id FROM corridor_expansion_plans ORDER BY created_at DESC,id DESC"))
    return [await _load_plan(session, row[0]) for row in rows.all()]


@admin_router.get("/expansions/{plan_id}/readiness", response_model=ExpansionReadinessResponse, operation_id="getCorridorExpansionReadiness")
async def expansion_readiness(
    plan_id: UUID,
    session: SessionDep,
    current_user: CurrentUserDep,
) -> ExpansionReadinessResponse:
    _require_admin(current_user)
    plan = await _load_plan(session, plan_id)
    blockers = await _readiness(session, plan)
    return ExpansionReadinessResponse(plan_id=plan_id, ready=not blockers, blockers=blockers)


@admin_router.post("/expansions/{plan_id}/approve", response_model=ExpansionPlanResponse, operation_id="approveCorridorExpansionPlan")
async def approve_expansion_plan(
    plan_id: UUID,
    session: SessionDep,
    current_user: CurrentUserDep,
) -> ExpansionPlanResponse:
    _require_admin(current_user)
    plan = await _load_plan(session, plan_id)
    if plan.state.value != "draft":
        raise ApiError(status_code=409, code="EXPANSION_PLAN_STATE_CONFLICT", message="Only draft expansion plans may be approved.")
    blockers = await _readiness(session, plan)
    if blockers:
        raise ApiError(status_code=409, code="EXPANSION_GATE_NOT_MET", message="Expansion evidence gate is not met: " + ", ".join(blockers))
    await session.execute(
        text("UPDATE corridor_expansion_plans SET state='approved',approved_by_user_id=:uid,approved_at=now(),updated_at=now() WHERE id=:id"),
        {"uid": current_user.id, "id": plan_id},
    )
    await append_audit_record(
        session,
        actor_user_id=current_user.id,
        subject_user_id=current_user.id,
        action="policy.expansion_approved",
        target_type="corridor_expansion_plan",
        target_id=plan_id,
        metadata={"source_corridor_id": str(plan.source_corridor_id), "target_jurisdiction_id": str(plan.target_jurisdiction_id)},
    )
    await session.commit()
    return await _load_plan(session, plan_id)


@admin_router.post("/expansions/{plan_id}/materialize", response_model=ExpansionPlanResponse, operation_id="materializeCorridorExpansionPlan")
async def materialize_expansion_plan(
    plan_id: UUID,
    session: SessionDep,
    current_user: CurrentUserDep,
) -> ExpansionPlanResponse:
    _require_admin(current_user)
    plan = await _load_plan(session, plan_id)
    if plan.state.value != "approved":
        raise ApiError(status_code=409, code="EXPANSION_PLAN_NOT_APPROVED", message="Expansion plan must be approved before corridor materialization.")
    blockers = await _readiness(session, plan)
    if blockers:
        raise ApiError(status_code=409, code="EXPANSION_GATE_STALE", message="Expansion evidence is no longer ready: " + ", ".join(blockers))
    corridor_id = uuid4()
    try:
        await session.execute(
            text(
                "INSERT INTO pilot_corridors "
                "(id,code,version,name,acquisition_cohort,min_latitude,min_longitude,max_latitude,max_longitude,created_by_user_id) "
                "VALUES (:id,:code,:version,:name,:cohort,:min_lat,:min_lon,:max_lat,:max_lon,:uid)"
            ),
            {
                "id": corridor_id,
                "code": plan.target_code,
                "version": plan.target_version,
                "name": plan.target_name,
                "cohort": plan.acquisition_cohort,
                "min_lat": plan.min_latitude,
                "min_lon": plan.min_longitude,
                "max_lat": plan.max_latitude,
                "max_lon": plan.max_longitude,
                "uid": current_user.id,
            },
        )
        for kind in ActivationKind:
            await session.execute(
                text("INSERT INTO pilot_activation_attestations (id,corridor_id,kind) VALUES (:id,:corridor_id,:kind)"),
                {"id": uuid4(), "corridor_id": corridor_id, "kind": kind.value},
            )
        await session.execute(
            text("UPDATE corridor_expansion_plans SET state='materialized',materialized_corridor_id=:corridor_id,updated_at=now() WHERE id=:id"),
            {"corridor_id": corridor_id, "id": plan_id},
        )
        await append_audit_record(
            session,
            actor_user_id=current_user.id,
            subject_user_id=current_user.id,
            action="policy.expansion_materialized",
            target_type="corridor_expansion_plan",
            target_id=plan_id,
            metadata={"corridor_id": str(corridor_id)},
        )
        await session.commit()
    except IntegrityError:
        await session.rollback()
        raise ApiError(status_code=409, code="TARGET_CORRIDOR_VERSION_EXISTS", message="Target corridor code/version already exists.") from None
    return await _load_plan(session, plan_id)
