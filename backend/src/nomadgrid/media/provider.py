from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol


@dataclass(frozen=True, slots=True)
class UploadAuthorization:
    url: str
    method: str
    headers: dict[str, str]
    expires_in_seconds: int


@dataclass(frozen=True, slots=True)
class ObjectMetadata:
    size_bytes: int
    content_type: str | None


class ObjectStorageError(RuntimeError):
    pass


class ObjectStorageProvider(Protocol):
    name: str

    def create_upload(
        self,
        *,
        key: str,
        content_type: str,
        max_bytes: int,
        expires_in_seconds: int,
    ) -> UploadAuthorization: ...

    def stat_object(self, key: str) -> ObjectMetadata: ...

    def get_object(self, key: str) -> bytes: ...

    def put_object(self, *, key: str, body: bytes, content_type: str) -> None: ...

    def delete_object(self, key: str) -> None: ...

    def create_download_url(self, *, key: str, expires_in_seconds: int) -> str: ...
