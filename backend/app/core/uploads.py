"""Shared bounded reader and content validation for uploaded files.

Starlette spools uploads to disk after a small threshold, but ``await
file.read()`` still loads the whole body into memory. Every upload endpoint
uses this helper so an oversized request is rejected after at most one extra
chunk instead of exhausting the API process.

Size limits alone are not enough: a renamed executable is still dangerous if a
browser or an operator later opens it. The validated reader checks the file
signature against the extension and the endpoint's allow-list before anything
is written to the upload directory.
"""
from __future__ import annotations

import io
import zipfile
from pathlib import Path

from fastapi import HTTPException, UploadFile

from app.core.config import settings

_CHUNK_SIZE = 1024 * 1024

_EXTENSION_TYPES = {
    ".pdf": "pdf",
    ".png": "image",
    ".jpg": "image",
    ".jpeg": "image",
    ".gif": "image",
    ".webp": "image",
    ".bmp": "image",
    ".mp4": "video",
    ".webm": "video",
    ".mov": "video",
    ".csv": "csv",
    ".txt": "text",
    ".docx": "docx",
    ".xlsx": "xlsx",
    ".xlsm": "xlsx",
    ".pptx": "pptx",
}

_IMAGE_SIGNATURES = (
    (b"\x89PNG\r\n\x1a\n", "image"),
    (b"\xff\xd8\xff", "image"),
    (b"GIF87a", "image"),
    (b"GIF89a", "image"),
    (b"BM", "image"),
)
_VIDEO_SIGNATURES = (
    (b"\x1a\x45\xdf\xa3", "video"),  # WebM/Matroska
)
_OLE_SIGNATURE = b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"


class UploadValidationError(ValueError):
    """The uploaded content is empty, unsafe, or does not match its extension."""


def _zip_office_type(content: bytes) -> str | None:
    try:
        with zipfile.ZipFile(io.BytesIO(content)) as archive:
            names = archive.namelist()
    except (zipfile.BadZipFile, OSError):
        return None
    if "[Content_Types].xml" not in names:
        return None
    if any(name.startswith("word/") for name in names):
        return "docx"
    if any(name.startswith("xl/") for name in names):
        return "xlsx"
    if any(name.startswith("ppt/") for name in names):
        return "pptx"
    return None


def detect_upload_type(content: bytes, filename: str) -> str | None:
    """Return the detected file type without trusting the client's filename."""
    if not content:
        return None
    if content.lstrip()[:5] == b"%PDF-":
        return "pdf"
    if content[:4] == b"RIFF" and content[8:12] == b"WEBP":
        return "image"
    for signature, kind in _IMAGE_SIGNATURES:
        if content.startswith(signature):
            return kind
    for signature, kind in _VIDEO_SIGNATURES:
        if content.startswith(signature):
            return kind
    if len(content) >= 12 and content[4:8] == b"ftyp":
        brand = content[8:12]
        if brand in {b"qt  ", b"isom", b"iso2", b"mp41", b"mp42", b"avc1", b"M4V "}:
            return "video"
    if content.startswith(b"PK\x03\x04"):
        return _zip_office_type(content)
    if content.startswith(_OLE_SIGNATURE):
        return "ole"
    return None


def _looks_like_text(content: bytes) -> bool:
    if b"\x00" in content[:4096]:
        return False
    try:
        content.decode("utf-8-sig")
    except UnicodeDecodeError:
        return False
    return True


def validate_upload_content(
    content: bytes,
    filename: str,
    *,
    allowed: set[str] | frozenset[str],
) -> str:
    """Validate size-independent content and return the detected type."""
    if not content:
        raise UploadValidationError("The uploaded file is empty.")
    suffix = Path(filename or "").suffix.lower()
    expected = _EXTENSION_TYPES.get(suffix)
    if expected is None:
        raise UploadValidationError(f"Unsupported file extension: {suffix or '(none)'}.")

    detected = detect_upload_type(content, filename)
    if expected in {"csv", "text"}:
        if not _looks_like_text(content):
            raise UploadValidationError(
                f"The uploaded {suffix} file is not valid UTF-8 text."
            )
        detected = expected
    elif detected is None:
        raise UploadValidationError(
            "The file content does not match a supported document, image, or video format."
        )

    if detected != expected:
        raise UploadValidationError(
            "The file content does not match its extension. Rename the original "
            "file instead of changing only its extension."
        )
    if detected not in allowed:
        allowed_text = ", ".join(sorted(allowed))
        raise UploadValidationError(
            f"Unsupported file type for this upload. Allowed types: {allowed_text}."
        )
    return detected


async def read_upload_limited(
    file: UploadFile,
    *,
    max_mb: int | None = None,
    label: str = "File",
) -> bytes:
    limit_mb = settings.MAX_UPLOAD_MB if max_mb is None else max_mb
    limit_bytes = max(1, limit_mb) * 1024 * 1024
    chunks: list[bytes] = []
    total = 0
    while True:
        chunk = await file.read(_CHUNK_SIZE)
        if not chunk:
            break
        total += len(chunk)
        if total > limit_bytes:
            raise HTTPException(
                status_code=413,
                detail=f"{label} exceeds the {limit_mb} MB upload limit.",
            )
        chunks.append(chunk)
    return b"".join(chunks)


async def read_upload_validated(
    file: UploadFile,
    *,
    allowed: set[str] | frozenset[str],
    max_mb: int | None = None,
    label: str = "File",
) -> bytes:
    """Read a bounded upload and reject content that does not match its type."""
    content = await read_upload_limited(file, max_mb=max_mb, label=label)
    try:
        validate_upload_content(content, file.filename or "", allowed=allowed)
    except UploadValidationError as exc:
        raise HTTPException(status_code=400, detail=f"{label}: {exc}") from exc
    return content


__all__ = [
    "UploadValidationError",
    "detect_upload_type",
    "read_upload_limited",
    "read_upload_validated",
    "validate_upload_content",
]
