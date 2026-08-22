from __future__ import annotations

import io

import pytest
from PIL import Image

from nomadgrid.media.service import sanitize_image
from nomadgrid.shared.errors import ApiError


def _jpeg_with_exif() -> bytes:
    image = Image.new("RGB", (1200, 800), "white")
    exif = Image.Exif()
    exif[0x010E] = "private-description"
    buffer = io.BytesIO()
    image.save(buffer, format="JPEG", quality=90, exif=exif)
    image.close()
    return buffer.getvalue()


def test_media_is_reencoded_to_webp_without_exif() -> None:
    sanitized = sanitize_image(_jpeg_with_exif(), max_pixels=5_000_000)
    with Image.open(io.BytesIO(sanitized.primary)) as image:
        assert image.format == "WEBP"
        assert image.width == 1200
        assert image.height == 800
        assert not image.getexif()
    with Image.open(io.BytesIO(sanitized.thumbnail)) as thumb:
        assert max(thumb.size) <= 640
    assert len(sanitized.sha256) == 64


def test_media_rejects_corrupt_bytes() -> None:
    with pytest.raises(ApiError) as exc_info:
        sanitize_image(b"not-an-image", max_pixels=5_000_000)
    assert exc_info.value.code == "MEDIA_DECODE_FAILED"


def test_media_rejects_pixel_bomb_before_processing() -> None:
    image = Image.new("RGB", (2000, 2000), "white")
    buffer = io.BytesIO()
    image.save(buffer, format="PNG")
    image.close()
    with pytest.raises(ApiError) as exc_info:
        sanitize_image(buffer.getvalue(), max_pixels=1_000_000)
    assert exc_info.value.code == "MEDIA_DIMENSIONS_INVALID"
