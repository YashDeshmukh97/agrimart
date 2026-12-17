from pathlib import Path
import re
from typing import Protocol
from uuid import uuid4

from fastapi import status

from app.core.config import settings
from app.core.exceptions import AppException

ALLOWED_IMAGE_CONTENT_TYPES: dict[str, str] = {
    "image/jpeg": ".jpg",
    "image/png": ".png",
    "image/webp": ".webp",
}

_SAFE_CROP_FILENAME_RE = re.compile(r"^[a-f0-9]{32}\.(jpg|png|webp)$")


def _detect_image_extension(data: bytes) -> tuple[str, str] | None:
    """Validate image magic bytes and return (content_type, extension) if supported."""
    if len(data) >= 3 and data[:3] == b"\xff\xd8\xff":
        return ("image/jpeg", ".jpg")
    if len(data) >= 8 and data[:8] == b"\x89PNG\r\n\x1a\n":
        return ("image/png", ".png")
    if len(data) >= 12 and data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return ("image/webp", ".webp")
    return None


class CropImageStorage(Protocol):
    """Storage abstraction for crop photos (local disk in dev, S3-compatible in cloud)."""

    def save_crop_image(self, data: bytes, claimed_content_type: str | None) -> tuple[str, str, int]:
        ...

    def resolve_crop_image_path(self, filename: str) -> Path:
        ...


class LocalCropImageStorage:
    """Stores validated crop images on local disk under UPLOAD_DIR/crops."""

    def __init__(self, base_dir: str | Path | None = None) -> None:
        self._base_dir = Path(base_dir or settings.UPLOAD_DIR) / "crops"

    def save_crop_image(self, data: bytes, claimed_content_type: str | None) -> tuple[str, str, int]:
        if not data:
            raise AppException(
                detail="Uploaded image file is empty.",
                code="INVALID_IMAGE_FILE",
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            )

        max_bytes = settings.MAX_CROP_IMAGE_UPLOAD_BYTES
        if len(data) > max_bytes:
            max_mb = max_bytes // (1024 * 1024)
            raise AppException(
                detail=f"Image file exceeds maximum allowed size of {max_mb} MB.",
                code="IMAGE_TOO_LARGE",
                status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            )

        normalized_claimed = (claimed_content_type or "").split(";")[0].strip().lower()
        if normalized_claimed and normalized_claimed not in ALLOWED_IMAGE_CONTENT_TYPES:
            raise AppException(
                detail="Unsupported image format. Only JPEG, PNG, and WebP images are allowed.",
                code="UNSUPPORTED_IMAGE_TYPE",
                status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            )

        detected = _detect_image_extension(data)
        if detected is None:
            raise AppException(
                detail="Invalid or corrupted image content. Only JPEG, PNG, and WebP files are allowed.",
                code="INVALID_IMAGE_FILE",
                status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            )

        detected_content_type, ext = detected
        self._base_dir.mkdir(parents=True, exist_ok=True)
        filename = f"{uuid4().hex}{ext}"
        target_path = (self._base_dir / filename).resolve()
        if target_path.parent != self._base_dir.resolve():
            raise AppException(
                detail="Invalid upload destination.",
                code="INVALID_IMAGE_FILE",
                status_code=status.HTTP_400_BAD_REQUEST,
            )
        target_path.write_bytes(data)

        url = f"{settings.API_V1_PREFIX}/crops/uploads/{filename}"
        return (url, detected_content_type, len(data))

    def resolve_crop_image_path(self, filename: str) -> Path:
        if not _SAFE_CROP_FILENAME_RE.match(filename):
            raise AppException(
                detail="Invalid image filename.",
                code="NOT_FOUND",
                status_code=status.HTTP_404_NOT_FOUND,
            )
        target_path = (self._base_dir / filename).resolve()
        if target_path.parent != self._base_dir.resolve() or not target_path.is_file():
            raise AppException(
                detail="Crop image not found.",
                code="NOT_FOUND",
                status_code=status.HTTP_404_NOT_FOUND,
            )
        return target_path


def get_crop_image_storage() -> CropImageStorage:
    """Factory returning the configured crop image storage backend."""
    return LocalCropImageStorage()
