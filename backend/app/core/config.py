"""Centralized configuration loaded from environment variables."""
from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parents[2]

# Load backend/.env for local development and process managers that do not
# inject variables themselves. Real environment variables always take priority.
load_dotenv(BASE_DIR / ".env", override=False)

DEFAULT_JWT_SECRET = "CHANGE_ME_USE_64_BYTE_RANDOM_SECRET_IN_PRODUCTION"
DEFAULT_ADMIN_SETUP_TOKEN = "VEMU-INITIAL-SETUP-TOKEN-CHANGE-ME"
DEFAULT_EXECUTOR_SECRET = "CHANGE_ME_EXECUTOR_INTERNAL_SECRET"


def _is_placeholder_secret(secret: str) -> bool:
    """True for the published template values, including minor variants."""
    return "CHANGE_ME" in secret.upper() or secret in {
        DEFAULT_JWT_SECRET,
        DEFAULT_ADMIN_SETUP_TOKEN,
        DEFAULT_EXECUTOR_SECRET,
    }


def production_config_errors(
    jwt_secret: str,
    admin_setup_token: str,
    executor_secret: str,
    cors_origins: list[str],
    alert_webhook_url: str = "",
    alert_webhook_secret: str = "",
    executor_sandbox: str | None = None,
    allow_unsandboxed_executor: bool = False,
) -> list[str]:
    """Return configuration problems that must block a production start.

    Development and test runs intentionally allow the documented placeholder
    values. Production must never start with a secret that is published in this
    repository, because anyone could forge tokens or call the executor.
    """
    errors: list[str] = []
    if (
        not jwt_secret
        or _is_placeholder_secret(jwt_secret)
        or len(jwt_secret) < 32
    ):
        errors.append(
            "JWT_SECRET_KEY must be a unique random secret of at least 32 characters."
        )
    if (
        not admin_setup_token
        or _is_placeholder_secret(admin_setup_token)
        or len(admin_setup_token) < 16
    ):
        errors.append(
            "ADMIN_SETUP_TOKEN must be a unique random secret of at least 16 characters."
        )
    if (
        not executor_secret
        or _is_placeholder_secret(executor_secret)
        or len(executor_secret) < 32
    ):
        errors.append(
            "EXECUTOR_SHARED_SECRET must be a unique random secret of at least 32 characters."
        )
    if not cors_origins or "*" in cors_origins:
        errors.append(
            "CORS_ORIGINS must list explicit front-end origins; '*' is not allowed."
        )
    if alert_webhook_url:
        if not alert_webhook_url.lower().startswith("https://"):
            errors.append("ALERT_WEBHOOK_URL must use HTTPS in production.")
        if len(alert_webhook_secret) < 32 or _is_placeholder_secret(alert_webhook_secret):
            errors.append(
                "ALERT_WEBHOOK_SECRET must be a unique random secret of at least "
                "32 characters when ALERT_WEBHOOK_URL is configured."
            )
    if executor_sandbox is not None:
        mode = executor_sandbox.strip().lower()
        if mode not in {"auto", "docker", "process", "disabled"}:
            errors.append(
                "EXECUTOR_SANDBOX must be one of: auto, docker, process, disabled."
            )
        if mode == "auto":
            errors.append(
                "EXECUTOR_SANDBOX must be set explicitly to 'docker' or 'disabled' "
                "in production (the development process runner is not a sandbox)."
            )
        if mode == "process" and not allow_unsandboxed_executor:
            errors.append(
                "EXECUTOR_SANDBOX=process is not permitted in production. Use "
                "Docker, disable coding, or explicitly accept the risk with "
                "EXECUTOR_ALLOW_UNSANDBOXED=true."
            )
    return errors


def mongodb_config_errors(uri: str, database_name: str) -> list[str]:
    """Return problems with the MongoDB connection settings."""
    errors: list[str] = []
    uri = (uri or "").strip()
    database_name = (database_name or "").strip()
    if not uri:
        errors.append("MONGODB_URI must be configured.")
    elif not uri.startswith(("mongodb://", "mongodb+srv://")):
        errors.append(
            "MONGODB_URI must start with mongodb:// or mongodb+srv://."
        )
    elif "CHANGE_ME" in uri.upper():
        errors.append("MONGODB_URI still contains a CHANGE_ME placeholder.")
    if not database_name:
        errors.append("MONGODB_DB must name the MongoDB database.")
    return errors


class Settings:
    PROJECT_NAME: str = os.getenv(
        "PROJECT_NAME",
        "VEMU Institute of Technology — Department of AI&ML Platform",
    )
    API_V1_PREFIX: str = "/api/v1"
    ENVIRONMENT: str = os.getenv("ENVIRONMENT", "development").strip().lower()

    # Database: MongoDB (Atlas or self-hosted). The URI may contain credentials,
    # so it is never logged or exposed by the API.
    MONGODB_URI: str = os.getenv("MONGODB_URI", "mongodb://127.0.0.1:27017")
    MONGODB_DB: str = os.getenv("MONGODB_DB", "vemu_aiml")
    MONGODB_SERVER_SELECTION_TIMEOUT_MS: int = int(
        os.getenv("MONGODB_SERVER_SELECTION_TIMEOUT_MS", "5000")
    )

    # JWT & Security
    JWT_SECRET_KEY: str = os.getenv(
        "JWT_SECRET_KEY",
        DEFAULT_JWT_SECRET,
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
    MAX_UPLOAD_MB: int = max(1, int(os.getenv("MAX_UPLOAD_MB", "15")))

    # Isolated Code Execution Service. Docker is the only supported production
    # sandbox; the process runner is a development convenience. "disabled"
    # turns coding submissions off for deployments that cannot run containers.
    EXECUTOR_SERVICE_URL: str = os.getenv("EXECUTOR_SERVICE_URL", "http://127.0.0.1:8100")
    EXECUTOR_SHARED_SECRET: str = os.getenv(
        "EXECUTOR_SHARED_SECRET",
        DEFAULT_EXECUTOR_SECRET,
    )
    EXECUTOR_SANDBOX: str = os.getenv("EXECUTOR_SANDBOX", "auto").strip().lower()
    EXECUTOR_DOCKER_IMAGE: str = os.getenv(
        "EXECUTOR_DOCKER_IMAGE", "vemu-executor:latest"
    )
    EXECUTOR_ALLOW_UNSANDBOXED: bool = os.getenv(
        "EXECUTOR_ALLOW_UNSANDBOXED", "false"
    ).strip().lower() in {"1", "true", "yes", "on"}
    CODING_EXECUTION_ENABLED: bool = (
        EXECUTOR_SANDBOX != "disabled"
        and os.getenv("CODING_EXECUTION_ENABLED", "true").strip().lower()
        in {"1", "true", "yes", "on"}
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

    # Backups. Archives contain the database and every uploaded file, so the
    # directory must be on a different disk from the live data in production.
    BACKUP_DIR: Path = Path(
        os.getenv("BACKUP_DIR", str(BASE_DIR / "backups"))
    )
    BACKUP_RETENTION_DAYS: int = max(0, int(os.getenv("BACKUP_RETENTION_DAYS", "14")))

    # Outbound notification delivery. When ALERT_WEBHOOK_URL is set, every
    # dispatch is POSTed to that endpoint with an HMAC-SHA256 signature.
    ALERT_WEBHOOK_URL: str = os.getenv("ALERT_WEBHOOK_URL", "").strip()
    ALERT_WEBHOOK_SECRET: str = os.getenv("ALERT_WEBHOOK_SECRET", "").strip()
    ALERT_TIMEOUT_SECONDS: float = float(os.getenv("ALERT_TIMEOUT_SECONDS", "10"))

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
    ADMIN_SETUP_TOKEN: str = os.getenv(
        "ADMIN_SETUP_TOKEN",
        DEFAULT_ADMIN_SETUP_TOKEN,
    )


settings = Settings()

if settings.ENVIRONMENT == "production":
    _production_errors = production_config_errors(
        settings.JWT_SECRET_KEY,
        settings.ADMIN_SETUP_TOKEN,
        settings.EXECUTOR_SHARED_SECRET,
        settings.CORS_ORIGINS,
        settings.ALERT_WEBHOOK_URL,
        settings.ALERT_WEBHOOK_SECRET,
        settings.EXECUTOR_SANDBOX,
        settings.EXECUTOR_ALLOW_UNSANDBOXED,
    )
    _production_errors += mongodb_config_errors(
        settings.MONGODB_URI, settings.MONGODB_DB
    )
    if _production_errors:
        raise RuntimeError(
            "Refusing to start with insecure production configuration:\n- "
            + "\n- ".join(_production_errors)
        )

settings.UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
(settings.UPLOAD_DIR / "documents").mkdir(parents=True, exist_ok=True)
(settings.UPLOAD_DIR / "images").mkdir(parents=True, exist_ok=True)
