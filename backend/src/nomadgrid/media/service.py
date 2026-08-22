from __future__ import annotations

import hashlib
import io
from dataclasses import dataclass

from PIL import Image, ImageFile, UnidentifiedImageError

from nomadgrid.shared.errors import ApiError

ImageFile.LOAD_TRUNCATED_IMAGES = False

_ALLOWED_FORMATS = {"JPEG", "PNG", "WEBP"}


@dataclass(frozen=True, slots=True)
class SanitizedImage:
    primary: bytes
    thumbnail: bytes
    sha256: str
    width_px: int
    height_px: int


def _open_image(body: bytes, *, max_pixels: int) -> Image.Image:
    try:
        with Image.open(io.BytesIO(body)) as probe:
            if probe.format not in _ALLOWED_FORMATS:
                raise ApiError(
                    status_code=422,
                    code="MEDIA_FORMAT_UNSUPPORTED",
                    message="Uploaded media format is not supported.",
                )
            width, height = probe.size
            if width <= 0 or height <= 0 or width * height > max_pixels:
                raise ApiError(
                    status_code=422,
                    code="MEDIA_DIMENSIONS_INVALID",
                    message="Uploaded media dimensions are not allowed.",
                )
            probe.verify()
        image: Image.Image = Image.open(io.BytesIO(body))
        image.load()
        if image.mode not in {"RGB", "RGBA"}:
            image = image.convert("RGB")
        elif image.mode == "RGBA":
            background = Image.new("RGB", image.size, "white")
            background.paste(image, mask=image.getchannel("A"))
            image = background
        return image
    except ApiError:
        raise
    except (UnidentifiedImageError, OSError, Image.DecompressionBombError) as exc:
        raise ApiError(
            status_code=422,
            code="MEDIA_DECODE_FAILED",
            message="Uploaded media could not be safely decoded.",
        ) from exc


def _encode_webp(image: Image.Image, *, max_long_edge: int) -> bytes:
    output = image.copy()
    output.thumbnail((max_long_edge, max_long_edge), Image.Resampling.LANCZOS)
    buffer = io.BytesIO()
    output.save(buffer, format="WEBP", quality=85, method=6, exif=b"")
    return buffer.getvalue()


def sanitize_image(body: bytes, *, max_pixels: int) -> SanitizedImage:
    image = _open_image(body, max_pixels=max_pixels)
    try:
        primary = _encode_webp(image, max_long_edge=2560)
        thumbnail = _encode_webp(image, max_long_edge=640)
        return SanitizedImage(
            primary=primary,
            thumbnail=thumbnail,
            sha256=hashlib.sha256(primary).hexdigest(),
            width_px=image.width,
            height_px=image.height,
        )
    finally:
        image.close()
