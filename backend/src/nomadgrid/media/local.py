from __future__ import annotations

import secrets
from dataclasses import dataclass

from nomadgrid.media.provider import ObjectMetadata, ObjectStorageError, UploadAuthorization


@dataclass(slots=True)
class _LocalUpload:
    key: str
    content_type: str
    max_bytes: int


class LocalObjectStorageProvider:
    """Process-local deterministic adapter for local development and tests only."""

    name = "local"

    def __init__(self) -> None:
        self._objects: dict[str, tuple[bytes, str]] = {}
        self._uploads: dict[str, _LocalUpload] = {}

    def create_upload(
        self,
        *,
        key: str,
        content_type: str,
        max_bytes: int,
        expires_in_seconds: int,
    ) -> UploadAuthorization:
        token = secrets.token_urlsafe(24)
        self._uploads[token] = _LocalUpload(key=key, content_type=content_type, max_bytes=max_bytes)
        return UploadAuthorization(
            url=f"/v1/media/local-upload/{token}",
            method="PUT",
            headers={"Content-Type": content_type},
            expires_in_seconds=expires_in_seconds,
        )

    def accept_upload(self, token: str, *, body: bytes, content_type: str | None) -> str:
        upload = self._uploads.pop(token, None)
        if upload is None:
            raise ObjectStorageError("Local upload authorization is invalid or already used")
        if len(body) > upload.max_bytes:
            raise ObjectStorageError("Local upload exceeds maximum size")
        if content_type != upload.content_type:
            raise ObjectStorageError("Local upload content type does not match authorization")
        self._objects[upload.key] = (body, upload.content_type)
        return upload.key

    def stat_object(self, key: str) -> ObjectMetadata:
        value = self._objects.get(key)
        if value is None:
            raise ObjectStorageError("Object not found")
        body, content_type = value
        return ObjectMetadata(size_bytes=len(body), content_type=content_type)

    def get_object(self, key: str) -> bytes:
        value = self._objects.get(key)
        if value is None:
            raise ObjectStorageError("Object not found")
        return value[0]

    def put_object(self, *, key: str, body: bytes, content_type: str) -> None:
        self._objects[key] = (body, content_type)

    def delete_object(self, key: str) -> None:
        self._objects.pop(key, None)

    def create_download_url(self, *, key: str, expires_in_seconds: int) -> str:
        del expires_in_seconds
        if key not in self._objects:
            raise ObjectStorageError("Object not found")
        return f"/v1/media/local-object/{key}"
