"""Password hashing (PBKDF2-HMAC-SHA256) and RFC 7519 HS256 JWT authentication."""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
import re
import secrets
import time
from typing import Any, Optional

from fastapi import Request

from app.core.config import settings

PBKDF2_ITERATIONS = 260_000

# Ambiguous characters (0/O, 1/I/l) are intentionally excluded so temporary
# passwords can be read aloud or copied without transcription mistakes.
_TEMP_LOWER = "abcdefghijkmnopqrstuvwxyz"
_TEMP_UPPER = "ABCDEFGHJKLMNPQRSTUVWXYZ"
_TEMP_DIGITS = "23456789"
_TEMP_ALPHABET = _TEMP_LOWER + _TEMP_UPPER + _TEMP_DIGITS


def generate_temporary_password(length: int = 10) -> str:
    """Generate a cryptographically secure 8-10 character temporary password.

    The password is guaranteed to contain at least one lowercase letter, one
    uppercase letter, and one digit. It is returned to the caller exactly once
    and must never be persisted in plain text.
    """
    if not 8 <= length <= 10:
        raise ValueError("Temporary password length must be between 8 and 10.")

    # Seed the required character classes first, then fill and shuffle with
    # secrets.randbelow so every position is uniformly random.
    chars = [
        secrets.choice(_TEMP_LOWER),
        secrets.choice(_TEMP_UPPER),
        secrets.choice(_TEMP_DIGITS),
    ]
    chars.extend(secrets.choice(_TEMP_ALPHABET) for _ in range(length - len(chars)))
    for index in range(len(chars) - 1, 0, -1):
        swap_index = secrets.randbelow(index + 1)
        chars[index], chars[swap_index] = chars[swap_index], chars[index]
    return "".join(chars)


def get_client_ip(request: Request) -> str:
    """Resolve the client IP, honouring a trusted reverse proxy.

    The Vite development proxy and the production Nginx/Render proxy set
    ``X-Forwarded-For`` so different clients keep independent rate-limit
    buckets. Only trust the header when ``TRUST_PROXY_HEADERS`` is enabled;
    otherwise use the socket peer address.

    The *last* address is used. A trusted proxy appends the address it actually
    saw, so taking the last entry prevents a client from spoofing its identity
    by sending a forged ``X-Forwarded-For`` value of its own.
    """
    if settings.TRUST_PROXY_HEADERS:
        forwarded = request.headers.get("x-forwarded-for", "")
        if forwarded:
            last = forwarded.rsplit(",", 1)[-1].strip()
            if last:
                return last[:64]
    return request.client.host if request.client else "unknown"


def password_policy_error(password: str) -> Optional[str]:
    """Return a user-facing explanation when a new password is too weak."""
    if len(password) < 8:
        return "New password must be at least 8 characters long."
    if len(password) > 128:
        return "New password must not exceed 128 characters."
    if not re.search(r"[a-z]", password):
        return "New password must contain at least one lowercase letter."
    if not re.search(r"[A-Z]", password):
        return "New password must contain at least one uppercase letter."
    if not re.search(r"\d", password):
        return "New password must contain at least one digit."
    return None


def hash_password(plain_password: str) -> str:
    """Hash a password with a per-user random salt using PBKDF2-HMAC-SHA256."""
    salt = secrets.token_hex(16)
    dk = hashlib.pbkdf2_hmac(
        "sha256",
        plain_password.encode("utf-8"),
        salt.encode("utf-8"),
        PBKDF2_ITERATIONS,
    )
    return f"pbkdf2_sha256${PBKDF2_ITERATIONS}${salt}${dk.hex()}"


def verify_password(plain_password: str, stored_hash: str) -> bool:
    """Constant-time password verification."""
    try:
        algo, iter_str, salt, expected_hex = stored_hash.split("$", 3)
        if algo != "pbkdf2_sha256":
            return False
        iterations = int(iter_str)
        dk = hashlib.pbkdf2_hmac(
            "sha256",
            plain_password.encode("utf-8"),
            salt.encode("utf-8"),
            iterations,
        )
        return hmac.compare_digest(dk.hex(), expected_hex)
    except Exception:
        return False


def _b64url_encode(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def _b64url_decode(data: str) -> bytes:
    padding = "=" * (-len(data) % 4)
    return base64.urlsafe_b64decode(data + padding)


def create_token(
    subject: str,
    role: str,
    token_type: str = "access",
    expires_seconds: Optional[int] = None,
    extra: Optional[dict[str, Any]] = None,
    token_version: int = 0,
) -> str:
    now = int(time.time())
    if expires_seconds is None:
        if token_type == "refresh":
            expires_seconds = settings.REFRESH_TOKEN_EXPIRE_DAYS * 86400
        else:
            expires_seconds = settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60
    header = {"alg": "HS256", "typ": "JWT"}
    payload: dict[str, Any] = {
        "sub": str(subject),
        "role": role,
        "type": token_type,
        "ver": int(token_version),
        "iat": now,
        "exp": now + expires_seconds,
        "jti": secrets.token_hex(12),
    }
    if extra:
        payload.update(extra)

    header_b64 = _b64url_encode(json.dumps(header, separators=(",", ":")).encode("utf-8"))
    payload_b64 = _b64url_encode(json.dumps(payload, separators=(",", ":")).encode("utf-8"))
    signing_input = f"{header_b64}.{payload_b64}".encode("ascii")
    sig = hmac.new(
        settings.JWT_SECRET_KEY.encode("utf-8"),
        signing_input,
        hashlib.sha256,
    ).digest()
    return f"{header_b64}.{payload_b64}.{_b64url_encode(sig)}"


def decode_token(token: str) -> Optional[dict[str, Any]]:
    """Verify signature and expiration of an HS256 JWT."""
    try:
        parts = token.split(".")
        if len(parts) != 3:
            return None
        header_b64, payload_b64, sig_b64 = parts
        signing_input = f"{header_b64}.{payload_b64}".encode("ascii")
        expected_sig = hmac.new(
            settings.JWT_SECRET_KEY.encode("utf-8"),
            signing_input,
            hashlib.sha256,
        ).digest()
        actual_sig = _b64url_decode(sig_b64)
        if not hmac.compare_digest(expected_sig, actual_sig):
            return None
        payload = json.loads(_b64url_decode(payload_b64).decode("utf-8"))
        if int(payload.get("exp", 0)) < int(time.time()):
            return None
        return payload
    except Exception:
        return None
