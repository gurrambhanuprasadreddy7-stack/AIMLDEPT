"""Centralized configuration loaded from environment variables."""
from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parents[2]

# Load backend/.env for local development and process managers that do not
# inject variables themselves. Real environment variables always take priority.
load_dotenv(BASE_DIR / ".env", override=False)


class Settings:
    PROJECT_NAME: str = os.getenv(
        "PROJECT_NAME",
        "VEMU Institute of Technology — Department of AI&ML Platform",
    )
    API_V1_PREFIX: str = "/api/v1"
    ENVIRONMENT: str = os.getenv("ENVIRONMENT", "development")

    # Database: SQLite for local dev, PostgreSQL URL for production
    DATABASE_URL: str = os.getenv(
        "DATABASE_URL",
        f"sqlite:///{BASE_DIR / 'vemu_aiml.db'}",
    )
    SQLITE_PATH: str = os.getenv(
        "SQLITE_PATH",
        str(BASE_DIR / "vemu_aiml.db"),
    )

    # JWT & Security
    JWT_SECRET_KEY: str = os.getenv(
        "JWT_SECRET_KEY",
        "CHANGE_ME_USE_64_BYTE_RANDOM_SECRET_IN_PRODUCTION",
    )
    JWT_ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = int(os.getenv("ACCESS_TOKEN_EXPIRE_MINUTES", "60"))
    REFRESH_TOKEN_EXPIRE_DAYS: int = int(os.getenv("REFRESH_TOKEN_EXPIRE_DAYS", "7"))

    # CORS
    CORS_ORIGINS: list[str] = [
        o.strip()
        for o in os.getenv(
            "CORS_ORIGINS",
            "http://localhost:5173,http://127.0.0.1:5173,"
            "http://localhost:5174,http://127.0.0.1:5174",
        ).split(",")
        if o.strip()
    ]

    # Trust X-Forwarded-For from a local reverse proxy such as the Vite dev
    # server. Keep this disabled when the API is exposed directly to clients,
    # because a client could spoof the header and bypass rate limits.
    TRUST_PROXY_HEADERS: bool = os.getenv(
        "TRUST_PROXY_HEADERS", "false"
    ).strip().lower() in {"1", "true", "yes", "on"}

    # File uploads
    UPLOAD_DIR: Path = Path(os.getenv("UPLOAD_DIR", str(BASE_DIR / "uploads")))
    MAX_UPLOAD_MB: int = int(os.getenv("MAX_UPLOAD_MB", "15"))

    # Isolated Code Execution Service (separate OS process, no Docker)
    EXECUTOR_SERVICE_URL: str = os.getenv("EXECUTOR_SERVICE_URL", "http://127.0.0.1:8100")
    EXECUTOR_SHARED_SECRET: str = os.getenv(
        "EXECUTOR_SHARED_SECRET",
        "CHANGE_ME_EXECUTOR_INTERNAL_SECRET",
    )
    EXECUTOR_TIMEOUT_SECONDS: int = int(os.getenv("EXECUTOR_TIMEOUT_SECONDS", "5"))
    EXECUTOR_MEMORY_LIMIT_MB: int = int(os.getenv("EXECUTOR_MEMORY_LIMIT_MB", "256"))

    # Rate limiting (requests per minute per IP)
    RATE_LIMIT_PER_MINUTE: int = int(os.getenv("RATE_LIMIT_PER_MINUTE", "120"))

    # Login brute-force protection. Failed attempts are tracked in memory for
    # the configured window; successful logins clear the per-account bucket.
    LOGIN_MAX_FAILED_ATTEMPTS: int = int(os.getenv("LOGIN_MAX_FAILED_ATTEMPTS", "5"))
    LOGIN_IP_MAX_FAILED_ATTEMPTS: int = int(os.getenv("LOGIN_IP_MAX_FAILED_ATTEMPTS", "25"))
    LOGIN_FAILURE_WINDOW_SECONDS: int = int(
        os.getenv("LOGIN_FAILURE_WINDOW_SECONDS", "900")
    )

    # Bulk student import limits. The credentials CSV is kept only in memory
    # for a short one-time download window and is never written to the database.
    BULK_IMPORT_MAX_ROWS: int = int(os.getenv("BULK_IMPORT_MAX_ROWS", "1000"))
    CREDENTIAL_LINK_TTL_SECONDS: int = int(
        os.getenv("CREDENTIAL_LINK_TTL_SECONDS", "300")
    )

    # Configurable Attendance Thresholds
    ATTENDANCE_WARNING_THRESHOLD: float = float(os.getenv("ATTENDANCE_WARNING_THRESHOLD", "75.0"))
    ATTENDANCE_CRITICAL_THRESHOLD: float = float(os.getenv("ATTENDANCE_CRITICAL_THRESHOLD", "65.0"))
    ATTENDANCE_EDIT_WINDOW_HOURS: int = int(os.getenv("ATTENDANCE_EDIT_WINDOW_HOURS", "48"))

    # Secure initial setup token (never allow public admin signup)
    ADMIN_SETUP_TOKEN: str = os.getenv("ADMIN_SETUP_TOKEN", "VEMU-INITIAL-SETUP-TOKEN-CHANGE-ME")


settings = Settings()
settings.UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
(settings.UPLOAD_DIR / "documents").mkdir(parents=True, exist_ok=True)
(settings.UPLOAD_DIR / "images").mkdir(parents=True, exist_ok=True)
