"""Shared bounded reader for uploaded files.

Starlette spools uploads to disk after a small threshold, but ``await
file.read()`` still loads the whole body into memory. Every upload endpoint
uses this helper so an oversized request is rejected after at most one extra
chunk instead of exhausting the API process.
"""
from __future__ import annotations

from fastapi import HTTPException, UploadFile

from app.core.config import settings

_CHUNK_SIZE = 1024 * 1024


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
