"""VEMU Institute of Technology — Department of AI&ML FastAPI Backend."""
from __future__ import annotations

import logging
import os
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

from app.api.admin_routes import router as admin_router
from app.api.auth_routes import router as auth_router
from app.api.public_routes import router as public_router
from app.api.student_routes import router as student_router
from app.api.academics_extended import router as academics_ext_router
from app.api.college_workflows import router as college_router
from app.attendance.routes import router as attendance_router
from app.coding.routes import router as coding_router
from app.core.config import settings
from app.database.db import close_client, get_client
from app.database.init_db import initialize_database
from app.examinations.routes import router as exam_router
from app.middleware.security_middleware import SecurityHeadersAndRateLimitMiddleware
from app.placements.routes import router as placement_router

logger = logging.getLogger("vemu.api")

IS_PRODUCTION = settings.ENVIRONMENT == "production"


@asynccontextmanager
async def lifespan(_app: FastAPI):
    # Clean bootstrap only: never seed demo accounts or sample exam content at runtime.
    initialize_database()
    try:
        yield
    finally:
        close_client()


app = FastAPI(
    title=settings.PROJECT_NAME,
    version="1.0.0",
    docs_url=None if IS_PRODUCTION else "/api/docs",
    redoc_url=None,
    openapi_url=None if IS_PRODUCTION else "/openapi.json",
    lifespan=lifespan,
)

app.add_middleware(SecurityHeadersAndRateLimitMiddleware)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type"],
)

# Only public media (gallery images/videos) is served statically. Uploaded
# documents — including portal-only year materials — are streamed through the
# authenticated/authorized download endpoints, so guessing a filename cannot
# bypass their publish/portal-only checks.
app.mount(
    "/uploads/images",
    StaticFiles(directory=str(settings.UPLOAD_DIR / "images")),
    name="uploads-images",
)

for r in (auth_router, public_router, student_router, academics_ext_router, college_router, attendance_router, exam_router, coding_router, placement_router, admin_router):
    app.include_router(r, prefix=settings.API_V1_PREFIX)


@app.exception_handler(Exception)
async def unhandled_exception_handler(request: Request, exc: Exception):
    """Log unexpected failures and avoid leaking stack traces to clients."""
    request_id = getattr(request.state, "request_id", "")
    logger.exception(
        "Unhandled error for %s %s (request_id=%s)",
        request.method,
        request.url.path,
        request_id,
    )
    return JSONResponse(
        status_code=500,
        content={
            "detail": "Internal server error. Please try again later.",
            "request_id": request_id,
        },
    )


@app.get("/health")
def health_check():
    """Readiness probe: verifies the database and upload directory are usable."""
    checks = {"database": "ok", "uploads": "ok"}
    try:
        get_client().admin.command("ping")
    except Exception:
        logger.exception("Health check: database is unavailable")
        checks["database"] = "unavailable"

    try:
        if not settings.UPLOAD_DIR.is_dir() or not os.access(settings.UPLOAD_DIR, os.W_OK):
            checks["uploads"] = "unwritable"
    except OSError:
        checks["uploads"] = "unwritable"

    healthy = all(value == "ok" for value in checks.values())
    payload = {
        "status": "healthy" if healthy else "degraded",
        "service": "vemu-aiml-backend",
        "environment": settings.ENVIRONMENT,
        "checks": checks,
    }
    if not healthy:
        return JSONResponse(status_code=503, content=payload)
    return payload
