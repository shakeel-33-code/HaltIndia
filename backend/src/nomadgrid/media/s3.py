from __future__ import annotations

from typing import Any

import boto3
from botocore.client import BaseClient
from botocore.exceptions import BotoCoreError, ClientError

from nomadgrid.media.provider import (
    ObjectMetadata,
    ObjectStorageError,
    UploadAuthorization,
)


class S3ObjectStorageProvider:
    name = "s3"

    def __init__(
        self,
        *,
        bucket: str,
        region: str | None = None,
        endpoint_url: str | None = None,
        public_base_url: str | None = None,
    ) -> None:
        self._bucket = bucket
        self._public_base_url = public_base_url.rstrip("/") if public_base_url else None
        self._client: BaseClient = boto3.client(
            "s3",
            region_name=region,
            endpoint_url=endpoint_url,
        )

    def _wrap(self, operation: str, callable_: Any) -> Any:
        try:
            return callable_()
        except (BotoCoreError, ClientError) as exc:
            raise ObjectStorageError(f"S3 {operation} failed") from exc

    def create_upload(
        self,
        *,
        key: str,
        content_type: str,
        max_bytes: int,
        expires_in_seconds: int,
    ) -> UploadAuthorization:
        del max_bytes
        url = self._wrap(
            "presign upload",
            lambda: self._client.generate_presigned_url(
                "put_object",
                Params={
                    "Bucket": self._bucket,
                    "Key": key,
                    "ContentType": content_type,
                },
                ExpiresIn=expires_in_seconds,
                HttpMethod="PUT",
            ),
        )
        return UploadAuthorization(
            url=str(url),
            method="PUT",
            headers={"Content-Type": content_type},
            expires_in_seconds=expires_in_seconds,
        )

    def stat_object(self, key: str) -> ObjectMetadata:
        response = self._wrap(
            "head object",
            lambda: self._client.head_object(Bucket=self._bucket, Key=key),
        )
        return ObjectMetadata(
            size_bytes=int(response["ContentLength"]),
            content_type=(str(response["ContentType"]) if response.get("ContentType") else None),
        )

    def get_object(self, key: str) -> bytes:
        response = self._wrap(
            "get object",
            lambda: self._client.get_object(Bucket=self._bucket, Key=key),
        )
        return bytes(response["Body"].read())

    def put_object(self, *, key: str, body: bytes, content_type: str) -> None:
        self._wrap(
            "put object",
            lambda: self._client.put_object(
                Bucket=self._bucket,
                Key=key,
                Body=body,
                ContentType=content_type,
                Metadata={"nomadgrid-sanitized": "true"},
            ),
        )

    def delete_object(self, key: str) -> None:
        self._wrap(
            "delete object",
            lambda: self._client.delete_object(Bucket=self._bucket, Key=key),
        )

    def create_download_url(self, *, key: str, expires_in_seconds: int) -> str:
        if self._public_base_url:
            return f"{self._public_base_url}/{key}"
        url = self._wrap(
            "presign download",
            lambda: self._client.generate_presigned_url(
                "get_object",
                Params={"Bucket": self._bucket, "Key": key},
                ExpiresIn=expires_in_seconds,
            ),
        )
        return str(url)
