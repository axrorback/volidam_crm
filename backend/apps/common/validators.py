from __future__ import annotations

from django.conf import settings
from PIL import Image, UnidentifiedImageError
from rest_framework import serializers

ALLOWED_IMAGE_FORMATS = {"JPEG", "PNG", "WEBP", "HEIF", "MPO"}


def validate_image_upload(file) -> None:
    if file.size > settings.MAX_IMAGE_UPLOAD_BYTES:
        raise serializers.ValidationError(
            f"Image is too large (max {settings.MAX_IMAGE_UPLOAD_BYTES // (1024 * 1024)} MB)."
        )
    try:
        pos = file.tell() if hasattr(file, "tell") else 0
        with Image.open(file) as img:
            fmt = img.format
            img.verify()
        file.seek(pos)
    except (UnidentifiedImageError, OSError, SyntaxError) as exc:
        raise serializers.ValidationError("Uploaded file is not a valid image.") from exc
    if fmt not in ALLOWED_IMAGE_FORMATS:
        raise serializers.ValidationError("Unsupported image format.")
