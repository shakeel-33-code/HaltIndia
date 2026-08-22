from __future__ import annotations

from contextlib import suppress
from datetime import UTC, datetime, timedelta
from typing import Annotated, cast
from uuid import UUID, uuid4

from fastapi import APIRouter, Body, Request, Response
from pydantic import BaseModel, Field
from sqlalchemy import text

from nomadgrid.identity.dependencies import CurrentUserDep, SessionDep
from nomadgrid.identity.types import UserRole
from nomadgrid.media.local import LocalObjectStorageProvider
from nomadgrid.media.provider import ObjectStorageError, ObjectStorageProvider
from nomadgrid.shared.audit import append_audit_record
from nomadgrid.shared.config import get_settings
from nomadgrid.shared.errors import ApiError

router = APIRouter(prefix="/v1/me/listings", tags=["listing-media"])
public_router = APIRouter(prefix="/v1/search/parking", tags=["parking-media"])
local_router = APIRouter(prefix="/v1/media", tags=["local-media"])


class MediaUploadCreate(BaseModel):
    mime_type: str = Field(pattern=r"^image/(jpeg|png|webp)$", max_length=80)
    size_bytes: int = Field(gt=0, le=15_000_000)
    purpose: str = Field(default="listing_photo", max_length=40)
    sort_order: int = Field(default=0, ge=0, le=100)


class MediaUploadResponse(BaseModel):
    id: UUID
    state: str
    upload_url: str
    upload_method: str
    upload_headers: dict[str, str]
    expires_at: datetime


class MediaItemResponse(BaseModel):
    id: UUID
    mime_type: str
    size_bytes: int
    purpose: str
    sort_order: int
    state: str
    width_px: int | None = None
    height_px: int | None = None
    processing_error_code: str | None = None


class PublicMediaResponse(BaseModel):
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


async def _owned_listing(session: SessionDep, user_id: UUID, listing_id: UUID) -> None:
    result = await session.execute(
        text(
            "SELECT 1 FROM parking_listings l JOIN properties p ON p.id=l.property_id "
            "WHERE l.id=:listing_id AND p.owner_user_id=:user_id AND l.state<>'archived'"
        ),
        {"listing_id": listing_id, "user_id": user_id},
    )
    if result.scalar_one_or_none() is None:
        raise ApiError(status_code=404, code="LISTING_NOT_FOUND", message="Listing not found.")


@router.post(
    "/{listing_id}/media/uploads",
    response_model=MediaUploadResponse,
    status_code=201,
    operation_id="createMyListingMediaUpload",
)
async def create_media_upload(
    listing_id: UUID,
    payload: MediaUploadCreate,
    request: Request,
    session: SessionDep,
    current_user: CurrentUserDep,
) -> MediaUploadResponse:
    _require_host(current_user)
    await _owned_listing(session, current_user.id, listing_id)
    settings = get_settings()
    if payload.size_bytes > settings.media_max_input_bytes:
        raise ApiError(
            status_code=422,
            code="MEDIA_TOO_LARGE",
            message="Uploaded media exceeds the configured size limit.",
        )
    media_id = uuid4()
    quarantine_key = f"quarantine/listings/{listing_id}/{media_id}"
    expires_at = datetime.now(UTC) + timedelta(seconds=settings.media_upload_expiry_seconds)
    provider = _provider(request)
    authorization = provider.create_upload(
        key=quarantine_key,
        content_type=payload.mime_type,
        max_bytes=settings.media_max_input_bytes,
        expires_in_seconds=settings.media_upload_expiry_seconds,
    )
    await session.execute(
        text(
            "INSERT INTO listing_media "
            "(id, listing_id, owner_user_id, storage_key, quarantine_key, mime_type, size_bytes, "
            "purpose, sort_order, state, upload_expires_at) VALUES "
            "(:id,:listing_id,:owner_user_id,:storage_key,:quarantine_key,:mime_type,:size_bytes,"
            ":purpose,:sort_order,'uploading',:expires_at)"
        ),
        {
            "id": media_id,
            "listing_id": listing_id,
            "owner_user_id": current_user.id,
            "storage_key": quarantine_key,
            "quarantine_key": quarantine_key,
            "mime_type": payload.mime_type,
            "size_bytes": payload.size_bytes,
            "purpose": payload.purpose,
            "sort_order": payload.sort_order,
            "expires_at": expires_at,
        },
    )
    await append_audit_record(
        session,
        actor_user_id=current_user.id,
        subject_user_id=current_user.id,
        action="listing.media_upload_created",
        target_type="listing_media",
        target_id=media_id,
    )
    await session.commit()
    return MediaUploadResponse(
        id=media_id,
        state="uploading",
        upload_url=authorization.url,
        upload_method=authorization.method,
        upload_headers=authorization.headers,
        expires_at=expires_at,
    )


@router.post(
    "/{listing_id}/media/{media_id}/complete",
    response_model=MediaItemResponse,
    operation_id="completeMyListingMediaUpload",
)
async def complete_media_upload(
    listing_id: UUID,
    media_id: UUID,
    request: Request,
    session: SessionDep,
    current_user: CurrentUserDep,
) -> MediaItemResponse:
    _require_host(current_user)
    result = await session.execute(
        text(
            "SELECT id,mime_type,size_bytes,purpose,sort_order,state,quarantine_key,"
            "upload_expires_at,width_px,height_px,processing_error_code "
            "FROM listing_media WHERE id=:media_id AND listing_id=:listing_id "
            "AND owner_user_id=:user_id FOR UPDATE"
        ),
        {"media_id": media_id, "listing_id": listing_id, "user_id": current_user.id},
    )
    row = result.mappings().one_or_none()
    if row is None:
        raise ApiError(status_code=404, code="MEDIA_NOT_FOUND", message="Media not found.")
    if row["state"] == "processing":
        return MediaItemResponse(**{key: row[key] for key in MediaItemResponse.model_fields})
    if row["state"] != "uploading":
        raise ApiError(
            status_code=409,
            code="MEDIA_STATE_CONFLICT",
            message="Media cannot be completed in its current state.",
        )
    if row["upload_expires_at"] is None or row["upload_expires_at"] < datetime.now(UTC):
        raise ApiError(
            status_code=410, code="MEDIA_UPLOAD_EXPIRED", message="Media upload expired."
        )
    quarantine_key = str(row["quarantine_key"])
    try:
        metadata = _provider(request).stat_object(quarantine_key)
    except ObjectStorageError as exc:
        raise ApiError(
            status_code=409,
            code="MEDIA_OBJECT_NOT_AVAILABLE",
            message="Uploaded media object is not available yet.",
        ) from exc
    settings = get_settings()
    if metadata.size_bytes <= 0 or metadata.size_bytes > settings.media_max_input_bytes:
        raise ApiError(
            status_code=422,
            code="MEDIA_TOO_LARGE",
            message="Uploaded media exceeds the configured size limit.",
        )
    await session.execute(
        text(
            "UPDATE listing_media SET state='processing', size_bytes=:size_bytes, "
            "processing_error_code=NULL WHERE id=:media_id"
        ),
        {"size_bytes": metadata.size_bytes, "media_id": media_id},
    )
    await session.execute(
        text(
            "INSERT INTO media_processing_jobs (id,media_id,status) "
            "VALUES (:id,:media_id,'pending') ON CONFLICT (media_id) DO NOTHING"
        ),
        {"id": uuid4(), "media_id": media_id},
    )
    await session.commit()
    return MediaItemResponse(
        id=media_id,
        mime_type=str(row["mime_type"]),
        size_bytes=metadata.size_bytes,
        purpose=str(row["purpose"]),
        sort_order=int(row["sort_order"]),
        state="processing",
    )


@router.get(
    "/{listing_id}/media",
    response_model=list[MediaItemResponse],
    operation_id="listMyListingMedia",
)
async def list_media(
    listing_id: UUID, session: SessionDep, current_user: CurrentUserDep
) -> list[MediaItemResponse]:
    _require_host(current_user)
    await _owned_listing(session, current_user.id, listing_id)
    result = await session.execute(
        text(
            "SELECT id,mime_type,size_bytes,purpose,sort_order,state,width_px,height_px,"
            "processing_error_code FROM listing_media "
            "WHERE listing_id=:listing_id AND owner_user_id=:user_id AND state<>'deleted' "
            "ORDER BY sort_order,created_at,id"
        ),
        {"listing_id": listing_id, "user_id": current_user.id},
    )
    return [MediaItemResponse(**dict(row)) for row in result.mappings().all()]


@router.delete(
    "/{listing_id}/media/{media_id}",
    status_code=204,
    operation_id="deleteMyListingMedia",
)
async def delete_media(
    listing_id: UUID,
    media_id: UUID,
    request: Request,
    session: SessionDep,
    current_user: CurrentUserDep,
) -> Response:
    _require_host(current_user)
    result = await session.execute(
        text(
            "SELECT state,quarantine_key,processed_key,thumbnail_key FROM listing_media "
            "WHERE id=:media_id AND listing_id=:listing_id AND owner_user_id=:user_id FOR UPDATE"
        ),
        {"media_id": media_id, "listing_id": listing_id, "user_id": current_user.id},
    )
    row = result.mappings().one_or_none()
    if row is None:
        raise ApiError(status_code=404, code="MEDIA_NOT_FOUND", message="Media not found.")
    was_ready = row["state"] == "ready"
    await session.execute(
        text("UPDATE listing_media SET state='deleted', processing_error_code=NULL WHERE id=:id"),
        {"id": media_id},
    )
    if was_ready:
        await session.execute(
            text("SELECT nomadgrid_invalidate_listing_verification(:listing_id)"),
            {"listing_id": listing_id},
        )
    await append_audit_record(
        session,
        actor_user_id=current_user.id,
        subject_user_id=current_user.id,
        action="listing.media_deleted",
        target_type="listing_media",
        target_id=media_id,
    )
    await session.commit()
    provider = _provider(request)
    for key in (row["quarantine_key"], row["processed_key"], row["thumbnail_key"]):
        if key:
            with suppress(ObjectStorageError):
                provider.delete_object(str(key))
    return Response(status_code=204)


@public_router.get(
    "/{listing_id}/media",
    response_model=list[PublicMediaResponse],
    operation_id="listPublicParkingMedia",
)
async def list_public_media(
    listing_id: UUID, request: Request, session: SessionDep
) -> list[PublicMediaResponse]:
    result = await session.execute(
        text(
            "SELECT m.id,m.purpose,m.sort_order,m.width_px,m.height_px,m.processed_key,"
            "m.thumbnail_key FROM listing_media m "
            "JOIN parking_listings l ON l.id=m.listing_id "
            "JOIN properties p ON p.id=l.property_id "
            "WHERE m.listing_id=:listing_id AND m.state='ready' "
            "AND l.state='published' AND l.verification_state='approved' "
            "AND l.approved_revision=l.verification_revision AND p.status='active' "
            "ORDER BY m.sort_order,m.created_at,m.id"
        ),
        {"listing_id": listing_id},
    )
    settings = get_settings()
    provider = _provider(request)
    items: list[PublicMediaResponse] = []
    for row in result.mappings().all():
        if not row["processed_key"] or not row["thumbnail_key"]:
            continue
        items.append(
            PublicMediaResponse(
                id=UUID(str(row["id"])),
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


@local_router.put("/local-upload/{token}", include_in_schema=False)
async def local_upload(
    token: str,
    request: Request,
    body: Annotated[bytes, Body(media_type="application/octet-stream")],
) -> Response:
    provider = _provider(request)
    if not isinstance(provider, LocalObjectStorageProvider):
        raise ApiError(status_code=404, code="NOT_FOUND", message="Resource not found.")
    try:
        provider.accept_upload(
            token,
            body=body,
            content_type=request.headers.get("content-type"),
        )
    except ObjectStorageError as exc:
        raise ApiError(
            status_code=400,
            code="LOCAL_MEDIA_UPLOAD_INVALID",
            message="Local media upload is invalid.",
        ) from exc
    return Response(status_code=204)


@local_router.get("/local-object/{key:path}", include_in_schema=False)
async def local_object(key: str, request: Request) -> Response:
    provider = _provider(request)
    if not isinstance(provider, LocalObjectStorageProvider):
        raise ApiError(status_code=404, code="NOT_FOUND", message="Resource not found.")
    try:
        body = provider.get_object(key)
    except ObjectStorageError as exc:
        raise ApiError(status_code=404, code="NOT_FOUND", message="Resource not found.") from exc
    return Response(content=body, media_type="image/webp")
