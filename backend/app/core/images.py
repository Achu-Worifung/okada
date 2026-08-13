"""Shared helpers for image uploads and serving.

Store logos/banners, item photos, rider documents and delivery proof photos all
go through the same tiny rules: accept a small set of raster formats, reject
empty bodies, cap the size, and sniff a media type from magic bytes so a browser
renders the bytes inline. Those rules lived duplicated in the verification and
delivery routers; they live here now so every image feature agrees.
"""
from __future__ import annotations

from app.core.exceptions import ValidationError

# Content types an uploaded image may arrive as, mapped to the stored extension.
IMAGE_EXTENSIONS: dict[str, str] = {
    "image/jpeg": ".jpg",
    "image/jpg": ".jpg",
    "image/png": ".png",
    "image/webp": ".webp",
}


def image_extension(content_type: str | None, data: bytes) -> str:
    """The stored extension for an uploaded image, or raise ``ValidationError``.

    Rejects an unsupported content type and an empty body — the two ways an
    upload arrives useless.
    """
    ext = IMAGE_EXTENSIONS.get((content_type or "").split(";")[0].strip())
    if ext is None:
        raise ValidationError("Image must be a JPG, PNG or WebP.")
    if not data:
        raise ValidationError("The uploaded image is empty.")
    return ext


def check_upload_size(data: bytes, max_bytes: int) -> None:
    """Reject an upload larger than ``max_bytes`` (0 disables the cap)."""
    if max_bytes and len(data) > max_bytes:
        mb = max_bytes / (1024 * 1024)
        raise ValidationError(f"Image is too large — keep it under {mb:.0f} MB.")


def sniff_media_type(data: bytes) -> str:
    """Best-effort content sniff from magic bytes so browsers render inline."""
    if data.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if data.startswith(b"\x89PNG"):
        return "image/png"
    if data.startswith(b"RIFF") and data[8:12] == b"WEBP":
        return "image/webp"
    if data.startswith(b"%PDF"):
        return "application/pdf"
    return "application/octet-stream"
