"""VEMU Institute of Technology — Department of AI&ML FastAPI Backend."""
from __future__ import annotations

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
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
from app.database.init_db import initialize_database
from app.examinations.routes import router as exam_router
from app.middleware.security_middleware import SecurityHeadersAndRateLimitMiddleware
from app.placements.routes import router as placement_router

app = FastAPI(
    title=settings.PROJECT_NAME,
    version="1.0.0",
    docs_url="/api/docs" if settings.ENVIRONMENT != "production" else None,
    redoc_url=None,
)

app.add_middleware(SecurityHeadersAndRateLimitMiddleware)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type"],
)

app.mount("/uploads", StaticFiles(directory=str(settings.UPLOAD_DIR)), name="uploads")

for r in (auth_router, public_router, student_router, academics_ext_router, college_router, attendance_router, exam_router, coding_router, placement_router, admin_router):
    app.include_router(r, prefix=settings.API_V1_PREFIX)


@app.on_event("startup")
def on_startup():
    # Clean bootstrap only: never seed demo accounts or sample exam content at runtime.
    initialize_database()


@app.get("/health")
def health_check():
    return {"status": "healthy", "service": "vemu-aiml-backend", "environment": settings.ENVIRONMENT}
