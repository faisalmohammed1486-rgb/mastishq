"""Local object storage adapter with strict path, MIME, and size validation."""

import hashlib
from pathlib import Path
from uuid import UUID, uuid4

from fastapi import status

from app.core.exceptions import AppError

ALLOWED_IMAGE_MIME_TYPES: dict[str, str] = {
    "image/jpeg": ".jpg",
    "image/png": ".png",
    "image/webp": ".webp",
}

ALLOWED_VOICE_MIME_TYPES: dict[str, str] = {
    "audio/webm": ".webm",
    "video/webm": ".webm",
    "audio/wav": ".wav",
    "audio/x-wav": ".wav",
    "audio/wave": ".wav",
    "audio/mpeg": ".mp3",
    "audio/mp3": ".mp3",
    "audio/mp4": ".m4a",
    "audio/m4a": ".m4a",
    "audio/x-m4a": ".m4a",
    "audio/ogg": ".ogg",
}


class LocalObjectStorage:
    """Patient-partitioned file storage with path-traversal protection."""

    def __init__(self, root_path: str, max_upload_bytes: int = 10 * 1024 * 1024) -> None:
        self._root = Path(root_path).resolve()
        self._max_upload_bytes = max_upload_bytes

    def save_memory_image(
        self,
        patient_id: UUID,
        memory_id: UUID,
        content: bytes,
        mime_type: str,
    ) -> tuple[str, str, int]:
        """Validate and persist a memory image, returning (storage_key, sha256_hex, size_bytes)."""
        return self._save_validated_image(
            relative_dir=f"patients/{patient_id}/memories/{memory_id}",
            content=content,
            mime_type=mime_type,
        )

    def save_person_photo(
        self,
        patient_id: UUID,
        family_member_id: UUID,
        content: bytes,
        mime_type: str,
    ) -> tuple[str, str, int]:
        """Validate and persist an enrollment photograph for a family member."""
        return self._save_validated_image(
            relative_dir=f"patients/{patient_id}/people/{family_member_id}",
            content=content,
            mime_type=mime_type,
        )

    def save_voice_message(
        self,
        patient_id: UUID,
        target_id: UUID,
        content: bytes,
        mime_type: str,
    ) -> tuple[str, str, int]:
        """Validate and persist a voluntary family voice message."""
        clean_mime = (mime_type or "").split(";")[0].strip().lower()
        if clean_mime not in ALLOWED_VOICE_MIME_TYPES:
            raise AppError(
                message=(
                    f"Unsupported audio MIME type '{clean_mime}'. "
                    "Allowed: WebM, WAV, MP3, M4A, OGG."
                ),
                code="invalid_media_type",
                status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            )
        byte_size = len(content)
        if byte_size == 0:
            raise AppError(
                message="Uploaded voice message is empty.",
                code="empty_upload",
                status_code=status.HTTP_400_BAD_REQUEST,
            )
        if byte_size > self._max_upload_bytes:
            raise AppError(
                message=(
                    f"Voice message exceeds maximum allowed size of {self._max_upload_bytes} bytes."
                ),
                code="file_too_large",
                status_code=status.HTTP_413_CONTENT_TOO_LARGE,
            )
        ext = ALLOWED_VOICE_MIME_TYPES[clean_mime]
        relative_key = f"patients/{patient_id}/voice/{target_id}/{uuid4()}{ext}"
        destination = self._resolve_safe_path(relative_key)
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_bytes(content)
        checksum = hashlib.sha256(content).hexdigest()
        return relative_key, checksum, byte_size

    def _save_validated_image(
        self,
        *,
        relative_dir: str,
        content: bytes,
        mime_type: str,
    ) -> tuple[str, str, int]:
        if mime_type not in ALLOWED_IMAGE_MIME_TYPES:
            raise AppError(
                message=f"Unsupported image MIME type '{mime_type}'. Allowed: JPEG, PNG, WebP.",
                code="invalid_media_type",
                status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            )

        byte_size = len(content)
        if byte_size == 0:
            raise AppError(
                message="Uploaded image file is empty.",
                code="empty_upload",
                status_code=status.HTTP_400_BAD_REQUEST,
            )
        if byte_size > self._max_upload_bytes:
            raise AppError(
                message=f"Image exceeds maximum allowed size of {self._max_upload_bytes} bytes.",
                code="file_too_large",
                status_code=status.HTTP_413_CONTENT_TOO_LARGE,
            )

        ext = ALLOWED_IMAGE_MIME_TYPES[mime_type]
        relative_key = f"{relative_dir}/{uuid4()}{ext}"
        destination = self._resolve_safe_path(relative_key)
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_bytes(content)

        checksum = hashlib.sha256(content).hexdigest()
        return relative_key, checksum, byte_size

    def read_bytes(self, storage_key: str) -> bytes:
        """Read bytes for a stored object after verifying path containment."""
        target = self._resolve_safe_path(storage_key)
        if not target.is_file():
            raise AppError(
                message="Stored media file was not found.",
                code="media_not_found",
                status_code=status.HTTP_404_NOT_FOUND,
            )
        return target.read_bytes()

    def delete_object(self, storage_key: str) -> None:
        """Delete a stored object if it exists."""
        target = self._resolve_safe_path(storage_key)
        if target.is_file():
            target.unlink()

    def _resolve_safe_path(self, storage_key: str) -> Path:
        candidate = (self._root / storage_key).resolve()
        if self._root not in candidate.parents and candidate != self._root:
            raise AppError(
                message="Invalid storage key path.",
                code="invalid_storage_key",
                status_code=status.HTTP_400_BAD_REQUEST,
            )
        return candidate
