from __future__ import annotations

from contextlib import suppress
from datetime import UTC, datetime, timedelta
from typing import cast
from uuid import UUID, uuid4

from fastapi import APIRouter, Request, Response
from pydantic import BaseModel, Field
from sqlalchemy import text

from nomadgrid.identity.dependencies import CurrentUserDep, SessionDep
from nomadgrid.identity.types import UserRole
from nomadgrid.media.provider import ObjectStorageError, ObjectStorageProvider
from nomadgrid.shared.audit import append_audit_record
from nomadgrid.shared.bookable_resources import load_bookable_resource
from nomadgrid.shared.config import get_settings
from nomadgrid.shared.errors import ApiError

router = APIRouter(prefix="/v1/me/stays", tags=["stay-media"])
public_router = APIRouter(prefix="/v1/search/stays", tags=["stay-media"])


class StayMediaUploadCreate(BaseModel):
    mime_type: str = Field(pattern=r"^image/(jpeg|png|webp)$", max_length=80)
    size_bytes: int = Field(gt=0, le=15_000_000)
    purpose: str = Field(default="room", max_length=40)
    sort_order: int = Field(default=0, ge=0, le=100)
    visibility: str = Field(default="public", pattern=r"^(public|verification_only)$")


class StayMediaUploadResponse(BaseModel):
    id: UUID
    state: str
    visibility: str
    upload_url: str
    upload_method: str
    upload_headers: dict[str, str]
    expires_at: datetime


class StayMediaItem(BaseModel):
    id: UUID
    mime_type: str
    size_bytes: int
    purpose: str
    sort_order: int
    visibility: str
    state: str
    width_px: int | None = None
    height_px: int | None = None
    processing_error_code: str | None = None


class PublicStayMedia(BaseModel):
    id: UUID
    purpose: str
    sort_order: int
    width_px: int
    height_px: int
    url: str
    thumbnail_url: str


def _provider(request: Request) -> ObjectStorageProvider:
    return cast(ObjectStorageProvider, request.app.state.object_storage_provider)


def _require_host(current_user: CurrentUserDep) -> None:
    if UserRole.HOST not in current_user.roles:
        raise ApiError(status_code=403, code="HOST_ROLE_REQUIRED", message="Host role required.")


@router.post(
    "/{stay_id}/media/uploads",
    response_model=StayMediaUploadResponse,
    status_code=201,
    operation_id="createMyStayMediaUpload",
)
async def create_upload(
    stay_id: UUID,
    payload: StayMediaUploadCreate,
    request: Request,
    session: SessionDep,
    current_user: CurrentUserDep,
) -> StayMediaUploadResponse:
    _require_host(current_user)
    context = await load_bookable_resource(session, stay_id, owner_user_id=current_user.id)
    if context.resource_type != "stay":
        raise ApiError(status_code=404, code="STAY_NOT_FOUND", message="Stay not found.")
    settings = get_settings()
    if payload.size_bytes > settings.media_max_input_bytes:
        raise ApiError(status_code=422, code="MEDIA_TOO_LARGE", message="Media is too large.")
    media_id = uuid4()
    quarantine_key = f"quarantine/stays/{stay_id}/{media_id}"
    expires_at = datetime.now(UTC) + timedelta(seconds=settings.media_upload_expiry_seconds)
    authorization = _provider(request).create_upload(
        key=quarantine_key,
        content_type=payload.mime_type,
        max_bytes=settings.media_max_input_bytes,
        expires_in_seconds=settings.media_upload_expiry_seconds,
    )
    await session.execute(
        text(
            "INSERT INTO listing_media "
            "(id,listing_id,resource_id,owner_user_id,storage_key,quarantine_key,mime_type,size_bytes,"
            "purpose,sort_order,state,upload_expires_at,visibility) VALUES "
            "(:id,NULL,:resource_id,:owner_user_id,:storage_key,:quarantine_key,:mime_type,:size_bytes,"
            ":purpose,:sort_order,'uploading',:expires_at,:visibility)"
        ),
        {
            "id": media_id,
            "resource_id": stay_id,
            "owner_user_id": current_user.id,
            "storage_key": quarantine_key,
            "quarantine_key": quarantine_key,
            "mime_type": payload.mime_type,
            "size_bytes": payload.size_bytes,
            "purpose": payload.purpose,
            "sort_order": payload.sort_order,
            "expires_at": expires_at,
            "visibility": payload.visibility,
        },
    )
    await append_audit_record(
        session,
        actor_user_id=current_user.id,
        subject_user_id=current_user.id,
        action="stay.media_upload_created",
        target_type="stay_media",
        target_id=media_id,
        metadata={"visibility": payload.visibility},
    )
    await session.commit()
    return StayMediaUploadResponse(
        id=media_id,
        state="uploading",
        visibility=payload.visibility,
        upload_url=authorization.url,
        upload_method=authorization.method,
        upload_headers=authorization.headers,
        expires_at=expires_at,
    )


@router.post(
    "/{stay_id}/media/{media_id}/complete",
    response_model=StayMediaItem,
    operation_id="completeMyStayMediaUpload",
)
async def complete_upload(
    stay_id: UUID,
    media_id: UUID,
    request: Request,
    session: SessionDep,
    current_user: CurrentUserDep,
) -> StayMediaItem:
    _require_host(current_user)
    await load_bookable_resource(session, stay_id, owner_user_id=current_user.id)
    result = await session.execute(
        text(
            "SELECT id,mime_type,size_bytes,purpose,sort_order,visibility,state,quarantine_key,"
            "upload_expires_at,width_px,height_px,processing_error_code FROM listing_media "
            "WHERE id=:media_id AND resource_id=:stay_id AND owner_user_id=:user_id FOR UPDATE"
        ),
        {"media_id": media_id, "stay_id": stay_id, "user_id": current_user.id},
    )
    row = result.mappings().one_or_none()
    if row is None:
        raise ApiError(status_code=404, code="MEDIA_NOT_FOUND", message="Media not found.")
    if row["state"] == "processing":
        return StayMediaItem.model_validate(dict(row))
    if row["state"] != "uploading":
        raise ApiError(
            status_code=409, code="MEDIA_STATE_CONFLICT", message="Media state conflict."
        )
    if row["upload_expires_at"] is None or row["upload_expires_at"] < datetime.now(UTC):
        raise ApiError(
            status_code=410, code="MEDIA_UPLOAD_EXPIRED", message="Media upload expired."
        )
    try:
        metadata = _provider(request).stat_object(str(row["quarantine_key"]))
    except ObjectStorageError as exc:
        raise ApiError(
            status_code=409,
            code="MEDIA_OBJECT_NOT_AVAILABLE",
            message="Uploaded media object is not available yet.",
        ) from exc
    settings = get_settings()
    if metadata.size_bytes <= 0 or metadata.size_bytes > settings.media_max_input_bytes:
        raise ApiError(status_code=422, code="MEDIA_TOO_LARGE", message="Media is too large.")
    await session.execute(
        text(
            "UPDATE listing_media SET state='processing',size_bytes=:size_bytes,"
            "processing_error_code=NULL WHERE id=:id"
        ),
        {"size_bytes": metadata.size_bytes, "id": media_id},
    )
    await session.execute(
        text(
            "INSERT INTO media_processing_jobs (id,media_id,status) VALUES (:id,:media_id,'pending') "
            "ON CONFLICT (media_id) DO NOTHING"
        ),
        {"id": uuid4(), "media_id": media_id},
    )
    await session.commit()
    return StayMediaItem(
        id=media_id,
        mime_type=str(row["mime_type"]),
        size_bytes=metadata.size_bytes,
        purpose=str(row["purpose"]),
        sort_order=int(row["sort_order"]),
        visibility=str(row["visibility"]),
        state="processing",
    )


@router.get("/{stay_id}/media", response_model=list[StayMediaItem], operation_id="listMyStayMedia")
async def list_media(
    stay_id: UUID, session: SessionDep, current_user: CurrentUserDep
) -> list[StayMediaItem]:
    _require_host(current_user)
    await load_bookable_resource(session, stay_id, owner_user_id=current_user.id)
    result = await session.execute(
        text(
            "SELECT id,mime_type,size_bytes,purpose,sort_order,visibility,state,width_px,height_px,"
            "processing_error_code FROM listing_media WHERE resource_id=:stay_id "
            "AND owner_user_id=:user_id AND state<>'deleted' ORDER BY sort_order,created_at,id"
        ),
        {"stay_id": stay_id, "user_id": current_user.id},
    )
    return [StayMediaItem.model_validate(dict(row)) for row in result.mappings().all()]


@router.delete("/{stay_id}/media/{media_id}", status_code=204, operation_id="deleteMyStayMedia")
async def delete_media(
    stay_id: UUID,
    media_id: UUID,
    request: Request,
    session: SessionDep,
    current_user: CurrentUserDep,
) -> Response:
    _require_host(current_user)
    await load_bookable_resource(session, stay_id, owner_user_id=current_user.id)
    result = await session.execute(
        text(
            "SELECT state,quarantine_key,processed_key,thumbnail_key FROM listing_media "
            "WHERE id=:id AND resource_id=:stay_id AND owner_user_id=:user_id FOR UPDATE"
        ),
        {"id": media_id, "stay_id": stay_id, "user_id": current_user.id},
    )
    row = result.mappings().one_or_none()
    if row is None:
        raise ApiError(status_code=404, code="MEDIA_NOT_FOUND", message="Media not found.")
    was_ready = row["state"] == "ready"
    await session.execute(
        text("UPDATE listing_media SET state='deleted' WHERE id=:id"), {"id": media_id}
    )
    if was_ready:
        await session.execute(
            text("SELECT nomadgrid_invalidate_stay_verification(:stay_id)"), {"stay_id": stay_id}
        )
    await session.commit()
    provider = _provider(request)
    for key in (row["quarantine_key"], row["processed_key"], row["thumbnail_key"]):
        if key:
            with suppress(ObjectStorageError):
                provider.delete_object(str(key))
    return Response(status_code=204)


@public_router.get(
    "/{stay_id}/media", response_model=list[PublicStayMedia], operation_id="listPublicStayMedia"
)
async def public_media(
    stay_id: UUID, request: Request, session: SessionDep
) -> list[PublicStayMedia]:
    result = await session.execute(
        text(
            "SELECT m.id,m.purpose,m.sort_order,m.width_px,m.height_px,m.processed_key,m.thumbnail_key "
            "FROM listing_media m JOIN stay_listings s ON s.id=m.resource_id "
            "JOIN properties p ON p.id=s.property_id WHERE m.resource_id=:stay_id "
            "AND m.state='ready' AND m.visibility='public' AND s.state='published' "
            "AND s.verification_state='approved' AND s.approved_revision=s.verification_revision "
            "AND p.status='active' ORDER BY m.sort_order,m.created_at,m.id"
        ),
        {"stay_id": stay_id},
    )
    provider = _provider(request)
    settings = get_settings()
    items: list[PublicStayMedia] = []
    for row in result.mappings().all():
        if not row["processed_key"] or not row["thumbnail_key"]:
            continue
        items.append(
            PublicStayMedia(
                id=row["id"],
                purpose=str(row["purpose"]),
                sort_order=int(row["sort_order"]),
                width_px=int(row["width_px"]),
                height_px=int(row["height_px"]),
                url=provider.create_download_url(
                    key=str(row["processed_key"]),
                    expires_in_seconds=settings.media_download_expiry_seconds,
                ),
                thumbnail_url=provider.create_download_url(
                    key=str(row["thumbnail_key"]),
                    expires_in_seconds=settings.media_download_expiry_seconds,
                ),
            )
        )
    return items
