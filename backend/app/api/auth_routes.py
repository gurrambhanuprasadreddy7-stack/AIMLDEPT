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
from app.database.db import db_session, log_audit, utc_now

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


class SetupStaffAccount(BaseModel):
    full_name: str = Field(..., min_length=2, max_length=120)
    email: str = Field(..., min_length=5, max_length=254)
    password: str = Field(..., min_length=10, max_length=128)


class InitialAdminSetupRequest(BaseModel):
    setup_token: str
    email: str = Field(..., min_length=5, max_length=254)
    full_name: str = Field(..., min_length=2, max_length=120)
    password: str = Field(..., min_length=10, max_length=128)
    # Optional linked staff logins created together with the first Super Admin.
    hod: SetupStaffAccount | None = None
    faculty: SetupStaffAccount | None = None


class ChangePasswordRequest(BaseModel):
    current_password: str = Field(..., min_length=1, max_length=128)
    new_password: str = Field(..., min_length=8, max_length=128)


def _setup_user_document(
    *, email: str, full_name: str, password: str, role: str, now: str
) -> dict:
    return {
        "email": email,
        "username": None,
        "full_name": full_name,
        "password_hash": hash_password(password),
        "role": role,
        "is_active": 1,
        "must_change_password": 0,
        "password_changed_at": None,
        "token_version": 0,
        "phone": "",
        "avatar_url": "",
        "last_login_at": None,
        "created_at": now,
        "updated_at": now,
    }


def _insert_setup_faculty_profile(
    db, *, user_id: int, email: str, full_name: str, role: str, now: str
) -> int:
    is_hod = role == "HOD"
    base_code = "VEMU-AIML-HOD" if is_hod else "VEMU-AIML-FAC1"
    employee_code = base_code
    suffix = 1
    while db.exists("faculty", {"employee_code": employee_code}):
        employee_code = f"{base_code}-{suffix}"
        suffix += 1
    return db.insert(
        "faculty",
        {
            "user_id": user_id,
            "employee_code": employee_code,
            "name": full_name,
            "designation": "Professor & Head of Department" if is_hod else "Assistant Professor",
            "qualifications": "",
            "specialization": "Artificial Intelligence & Machine Learning",
            "experience_years": 0.0,
            "email": email,
            "photo_url": "",
            "research_interests": "",
            "publications_json": [],
            "certifications_json": [],
            "achievements_json": [],
            "bio": "",
            "is_placeholder": 0,
            "is_portal_only": 0,
            "is_published": 1,
            "created_at": now,
            "updated_at": now,
        },
    )


@router.post("/setup-admin", status_code=status.HTTP_201_CREATED)
def setup_first_admin(payload: InitialAdminSetupRequest, request: Request):
    """Secure one-time bootstrap for Super Admin, with optional HOD and Faculty logins."""
    if not hmac.compare_digest(
        payload.setup_token.encode("utf-8"),
        settings.ADMIN_SETUP_TOKEN.encode("utf-8"),
    ):
        raise HTTPException(status_code=403, detail="Invalid setup token.")

    planned: list[tuple[str, str, str, str]] = [
        (
            "SUPER_ADMIN",
            payload.full_name.strip(),
            payload.email.lower().strip(),
            payload.password,
        )
    ]
    for role, account in (("HOD", payload.hod), ("FACULTY", payload.faculty)):
        if account is None:
            continue
        planned.append(
            (
                role,
                account.full_name.strip(),
                account.email.lower().strip(),
                account.password,
            )
        )

    seen_emails: set[str] = set()
    for role, full_name, email, password in planned:
        if not full_name:
            raise HTTPException(status_code=422, detail=f"{role} full name is required.")
        if email in seen_emails:
            raise HTTPException(
                status_code=422,
                detail="Each account must use a unique email address.",
            )
        seen_emails.add(email)
        policy_error = password_policy_error(password)
        if policy_error:
            raise HTTPException(
                status_code=422,
                detail=f"{role} account: {policy_error}",
            )

    with db_session() as db:
        if db.count("users", {"role": "SUPER_ADMIN"}) > 0:
            raise HTTPException(
                status_code=409,
                detail="Initial Super Admin already exists. Public admin registration is disabled.",
            )
        for _role, _name, email, _password in planned:
            if db.exists("users", {"email": email}):
                raise HTTPException(
                    status_code=409,
                    detail="An account with this email already exists.",
                )

        now = utc_now()
        created_user_ids: list[int] = []
        created_faculty_ids: list[int] = []
        accounts: dict[str, dict] = {}
        try:
            admin_id = db.insert(
                "users",
                _setup_user_document(
                    email=planned[0][2],
                    full_name=planned[0][1],
                    password=planned[0][3],
                    role="SUPER_ADMIN",
                    now=now,
                ),
            )
            created_user_ids.append(admin_id)
            accounts["super_admin"] = {
                "user_id": admin_id,
                "email": planned[0][2],
                "role": "SUPER_ADMIN",
            }
            log_audit(
                db,
                admin_id,
                "SUPER_ADMIN",
                "SETUP_INITIAL_ADMIN",
                "user",
                str(admin_id),
                {"email": planned[0][2]},
                get_client_ip(request),
            )

            for role, full_name, email, password in planned[1:]:
                uid = db.insert(
                    "users",
                    _setup_user_document(
                        email=email,
                        full_name=full_name,
                        password=password,
                        role=role,
                        now=now,
                    ),
                )
                created_user_ids.append(uid)
                fid = _insert_setup_faculty_profile(
                    db,
                    user_id=uid,
                    email=email,
                    full_name=full_name,
                    role=role,
                    now=now,
                )
                created_faculty_ids.append(fid)
                accounts[role.lower()] = {
                    "user_id": uid,
                    "faculty_id": fid,
                    "email": email,
                    "role": role,
                }
                log_audit(
                    db,
                    admin_id,
                    "SUPER_ADMIN",
                    f"SETUP_{role}_ACCOUNT",
                    "faculty",
                    str(fid),
                    {"email": email, "role": role},
                    get_client_ip(request),
                )
        except Exception:
            # Keep setup retryable if a later insert fails mid-way.
            for fid in reversed(created_faculty_ids):
                db.delete_one("faculty", {"id": fid})
            for uid in reversed(created_user_ids):
                db.delete_one("users", {"id": uid})
            raise

    created_roles = ["Super Admin"]
    if "hod" in accounts:
        created_roles.append("HOD")
    if "faculty" in accounts:
        created_roles.append("Faculty")
    message = (
        f"{', '.join(created_roles)} account{'s' if len(created_roles) > 1 else ''} "
        "created successfully."
    )
    return {"message": message, "user_id": admin_id, "accounts": accounts}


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

    with db_session() as db:
        if "@" in identifier:
            user = db.find_one("users", {"email": identifier})
        else:
            # Usernames are stored lowercase; the collation index also makes
            # this lookup case-insensitive at the database level.
            user = db.find_one("users", {"username": identifier})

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
        now = utc_now()
        db.update_one("users", {"id": user["id"]}, {"$set": {"last_login_at": now}})
        log_audit(
            db,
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
    with db_session() as db:
        user = db.find_one(
            "users",
            {"id": user_id},
            projection={
                "_id": 0,
                "id": 1,
                "email": 1,
                "username": 1,
                "role": 1,
                "is_active": 1,
                "must_change_password": 1,
                "token_version": 1,
            },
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

    with db_session() as db:
        row = db.find_one(
            "users",
            {"id": current_user["id"]},
            projection={"_id": 0, "password_hash": 1},
        )
        if not row or not verify_password(payload.current_password, row["password_hash"]):
            raise HTTPException(status_code=400, detail="Current password is incorrect.")
        now = utc_now()
        updated = db.increment(
            "users",
            {"id": current_user["id"]},
            "token_version",
            1,
            set_fields={
                "password_hash": hash_password(payload.new_password),
                "must_change_password": 0,
                "password_changed_at": now,
                "updated_at": now,
            },
        )
        new_version = int(updated["token_version"])
        log_audit(
            db,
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
    with db_session() as db:
        db.increment(
            "users",
            {"id": current_user["id"]},
            "token_version",
            1,
            set_fields={"updated_at": utc_now()},
        )
        log_audit(
            db,
            current_user["id"],
            current_user["role"],
            "LOGOUT_ALL_SESSIONS",
            "user",
            str(current_user["id"]),
        )
    response.headers["Cache-Control"] = "no-store, max-age=0"
    response.headers["Pragma"] = "no-cache"
    return {"message": "Signed out. All sessions have been revoked."}
