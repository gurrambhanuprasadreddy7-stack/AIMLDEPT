"""Authentication routes: login, refresh token, current profile, secure first-admin setup.

Students created by the bulk login generator authenticate with their roll
number (the username) instead of email. Login accepts either an email address
or a username in any of the ``email``, ``username``, or ``identifier`` fields.
"""
from __future__ import annotations

import hmac
import re

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from pydantic import BaseModel, Field, model_validator

from app.core.auth import get_current_user
from app.core.config import settings
from app.core.rate_limit import (
    clear_login_failures,
    login_retry_after,
    record_login_failure,
)
from app.core.security import (
    create_token,
    decode_token,
    get_client_ip,
    hash_password,
    password_policy_error,
    verify_password,
)
from app.database.db import db_session, log_audit, row_to_dict, utc_now

router = APIRouter(prefix="/auth", tags=["Authentication"])

# A syntactically valid PBKDF2 hash used only to keep unknown-user response
# timing close to the real verification path. It will never match a password.
_DUMMY_PASSWORD_HASH = (
    "pbkdf2_sha256$260000$00000000000000000000000000000000$" + ("0" * 64)
)


class LoginRequest(BaseModel):
    # At least one of email/username/identifier is required. Keeping all three
    # names supports the existing email-based clients and new roll-number login.
    email: str | None = Field(default=None, max_length=254)
    username: str | None = Field(default=None, max_length=40)
    identifier: str | None = Field(default=None, max_length=254)
    password: str = Field(..., min_length=1, max_length=128)

    @model_validator(mode="after")
    def _require_identifier(self) -> "LoginRequest":
        candidates = (self.email, self.username, self.identifier)
        if not any(value and value.strip() for value in candidates):
            raise ValueError("Provide a username or email address.")
        return self


class RefreshRequest(BaseModel):
    refresh_token: str = Field(..., min_length=10, max_length=4096)


class InitialAdminSetupRequest(BaseModel):
    setup_token: str
    email: str = Field(..., min_length=5, max_length=254)
    full_name: str = Field(..., min_length=2, max_length=120)
    password: str = Field(..., min_length=10, max_length=128)


class ChangePasswordRequest(BaseModel):
    current_password: str = Field(..., min_length=1, max_length=128)
    new_password: str = Field(..., min_length=8, max_length=128)


@router.post("/setup-admin", status_code=status.HTTP_201_CREATED)
def setup_first_admin(payload: InitialAdminSetupRequest, request: Request):
    """Secure one-time Super Admin bootstrap. Public admin registration is disabled."""
    if not hmac.compare_digest(
        payload.setup_token.encode("utf-8"),
        settings.ADMIN_SETUP_TOKEN.encode("utf-8"),
    ):
        raise HTTPException(status_code=403, detail="Invalid setup token.")
    with db_session() as conn:
        existing_admin = conn.execute(
            "SELECT COUNT(*) FROM users WHERE role = 'SUPER_ADMIN'"
        ).fetchone()[0]
        if existing_admin > 0:
            raise HTTPException(
                status_code=409,
                detail="Initial Super Admin already exists. Public admin registration is disabled.",
            )
        cur = conn.execute(
            """
            INSERT INTO users (email, full_name, password_hash, role, is_active, created_at, updated_at)
            VALUES (?, ?, ?, 'SUPER_ADMIN', 1, ?, ?)
            """,
            (payload.email.lower().strip(), payload.full_name.strip(), hash_password(payload.password), utc_now(), utc_now()),
        )
        admin_id = cur.lastrowid
        log_audit(
            conn,
            admin_id,
            "SUPER_ADMIN",
            "SETUP_INITIAL_ADMIN",
            "user",
            str(admin_id),
            {"email": payload.email.lower().strip()},
            get_client_ip(request),
        )
    return {"message": "Super Admin created successfully.", "user_id": admin_id}


@router.post("/login")
def login(payload: LoginRequest, request: Request, response: Response):
    """Authenticate with email or roll-number username and return JWT tokens.

    Failed attempts are rate limited per (IP, identifier) pair. Error messages
    for unknown accounts and wrong passwords are intentionally identical to
    avoid account enumeration.
    """
    # Never let a browser or proxy cache a response containing tokens.
    response.headers["Cache-Control"] = "no-store, max-age=0"
    response.headers["Pragma"] = "no-cache"

    raw_identifier = payload.username or payload.identifier or payload.email or ""
    identifier = re.sub(r"[\x00-\x1f\x7f]", "", raw_identifier).strip().lower()
    if not identifier:
        raise HTTPException(
            status_code=400,
            detail="A username or email address is required.",
        )
    if len(identifier) > 254:
        raise HTTPException(status_code=400, detail="The username or email is too long.")

    client_ip = get_client_ip(request)
    retry_after = login_retry_after(client_ip, identifier)
    if retry_after:
        raise HTTPException(
            status_code=429,
            detail=(
                "Too many failed login attempts. Try again in "
                f"{retry_after} seconds."
            ),
            headers={"Retry-After": str(retry_after)},
        )

    with db_session() as conn:
        if "@" in identifier:
            user = row_to_dict(
                conn.execute(
                    "SELECT * FROM users WHERE LOWER(email) = ?",
                    (identifier,),
                ).fetchone()
            )
        else:
            user = row_to_dict(
                conn.execute(
                    "SELECT * FROM users WHERE username = ? COLLATE NOCASE",
                    (identifier,),
                ).fetchone()
            )

        if not user:
            # Equalize the response time for unknown accounts.
            verify_password(payload.password, _DUMMY_PASSWORD_HASH)
            record_login_failure(client_ip, identifier)
            raise HTTPException(
                status_code=401,
                detail="Invalid username/email or password.",
            )
        if not verify_password(payload.password, user["password_hash"]):
            record_login_failure(client_ip, identifier)
            raise HTTPException(
                status_code=401,
                detail="Invalid username/email or password.",
            )
        if not user["is_active"]:
            raise HTTPException(
                status_code=403,
                detail="Account is deactivated. Contact the administrator.",
            )

        clear_login_failures(client_ip, identifier)
        conn.execute(
            "UPDATE users SET last_login_at = ? WHERE id = ?",
            (utc_now(), user["id"]),
        )
        log_audit(
            conn,
            user["id"],
            user["role"],
            "LOGIN",
            "user",
            str(user["id"]),
            {"must_change_password": bool(user["must_change_password"])},
            client_ip,
        )
        access_token = create_token(
            str(user["id"]), user["role"], "access", token_version=user["token_version"]
        )
        refresh_token = create_token(
            str(user["id"]), user["role"], "refresh", token_version=user["token_version"]
        )

    if user["must_change_password"]:
        response.headers["X-Password-Change-Required"] = "true"
    return {
        "access_token": access_token,
        "refresh_token": refresh_token,
        "token_type": "bearer",
        "must_change_password": bool(user["must_change_password"]),
        "user": {
            "id": user["id"],
            "email": user["email"],
            "username": user["username"],
            "full_name": user["full_name"],
            "role": user["role"],
            "must_change_password": bool(user["must_change_password"]),
        },
    }


@router.post("/refresh")
def refresh_token(payload: RefreshRequest, response: Response):
    decoded = decode_token(payload.refresh_token)
    if not decoded or decoded.get("type") != "refresh":
        raise HTTPException(status_code=401, detail="Invalid or expired refresh token.")
    user_id = int(decoded["sub"])
    with db_session() as conn:
        user = row_to_dict(
            conn.execute(
                """
                SELECT id, email, username, role, is_active, must_change_password,
                       token_version
                FROM users WHERE id = ?
                """,
                (user_id,),
            ).fetchone()
        )
        if not user or not user["is_active"]:
            raise HTTPException(status_code=401, detail="User no longer active.")
        if int(decoded.get("ver", 0)) != int(user["token_version"]):
            raise HTTPException(
                status_code=401,
                detail="Session has been revoked. Please sign in again.",
            )
    response.headers["Cache-Control"] = "no-store, max-age=0"
    response.headers["Pragma"] = "no-cache"
    if user["must_change_password"]:
        response.headers["X-Password-Change-Required"] = "true"
    return {
        "access_token": create_token(
            str(user["id"]), user["role"], "access", token_version=user["token_version"]
        ),
        "refresh_token": create_token(
            str(user["id"]), user["role"], "refresh", token_version=user["token_version"]
        ),
        "token_type": "bearer",
        "must_change_password": bool(user["must_change_password"]),
        "user": {
            "id": user["id"],
            "email": user["email"],
            "username": user["username"],
            "role": user["role"],
            "must_change_password": bool(user["must_change_password"]),
        },
    }


@router.get("/me")
def get_me(current_user: dict = Depends(get_current_user)):
    return current_user


@router.post("/change-password")
def change_password(
    payload: ChangePasswordRequest,
    response: Response,
    current_user: dict = Depends(get_current_user),
):
    """Replace the current password and clear the first-login force flag.

    This endpoint remains available while ``must_change_password`` is true, so
    a student holding a temporary password can complete the mandatory change.
    New tokens are returned so the client does not need to log in again.
    """
    policy_error = password_policy_error(payload.new_password)
    if policy_error:
        raise HTTPException(status_code=400, detail=policy_error)
    if payload.new_password == payload.current_password:
        raise HTTPException(
            status_code=400,
            detail="New password must be different from the current password.",
        )

    with db_session() as conn:
        row = conn.execute(
            "SELECT password_hash FROM users WHERE id = ?",
            (current_user["id"],),
        ).fetchone()
        if not row or not verify_password(payload.current_password, row["password_hash"]):
            raise HTTPException(status_code=400, detail="Current password is incorrect.")
        conn.execute(
            """
            UPDATE users
            SET password_hash = ?, must_change_password = 0,
                password_changed_at = ?, updated_at = ?,
                token_version = token_version + 1
            WHERE id = ?
            """,
            (
                hash_password(payload.new_password),
                utc_now(),
                utc_now(),
                current_user["id"],
            ),
        )
        new_version = int(
            conn.execute(
                "SELECT token_version FROM users WHERE id = ?",
                (current_user["id"],),
            ).fetchone()[0]
        )
        log_audit(
            conn,
            current_user["id"],
            current_user["role"],
            "CHANGE_PASSWORD",
            "user",
            str(current_user["id"]),
        )
        access_token = create_token(
            str(current_user["id"]),
            current_user["role"],
            "access",
            token_version=new_version,
        )
        refresh_token = create_token(
            str(current_user["id"]),
            current_user["role"],
            "refresh",
            token_version=new_version,
        )

    response.headers["Cache-Control"] = "no-store, max-age=0"
    response.headers["Pragma"] = "no-cache"
    return {
        "message": "Password changed successfully.",
        "must_change_password": False,
        "access_token": access_token,
        "refresh_token": refresh_token,
        "token_type": "bearer",
    }


@router.post("/logout")
def logout(response: Response, current_user: dict = Depends(get_current_user)):
    """Invalidate every access/refresh token issued for this account."""
    with db_session() as conn:
        conn.execute(
            "UPDATE users SET token_version = token_version + 1, updated_at = ? "
            "WHERE id = ?",
            (utc_now(), current_user["id"]),
        )
        log_audit(
            conn,
            current_user["id"],
            current_user["role"],
            "LOGOUT_ALL_SESSIONS",
            "user",
            str(current_user["id"]),
        )
    response.headers["Cache-Control"] = "no-store, max-age=0"
    response.headers["Pragma"] = "no-cache"
    return {"message": "Signed out. All sessions have been revoked."}

