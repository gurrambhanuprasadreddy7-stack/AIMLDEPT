"""FastAPI authentication and Role-Based Access Control (RBAC) dependencies."""
from __future__ import annotations

from typing import Any, Callable

from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.core.security import decode_token
from app.database.db import db_session

bearer_scheme = HTTPBearer(auto_error=False)

# When a student is holding an admin-issued temporary password, only these
# endpoints remain available: one to inspect the flag and one to clear it.
_PASSWORD_CHANGE_ALLOWED_SUFFIXES = ("/auth/me", "/auth/change-password", "/auth/logout")


def get_current_user(
    request: Request,
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
) -> dict[str, Any]:
    if credentials is None or not credentials.credentials:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    payload = decode_token(credentials.credentials)
    if not payload or payload.get("type") != "access":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired access token.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    user_id = int(payload["sub"])
    with db_session() as db:
        user = db.find_one(
            "users",
            {"id": user_id},
            projection={
                "_id": 0,
                "id": 1,
                "email": 1,
                "username": 1,
                "full_name": 1,
                "role": 1,
                "is_active": 1,
                "must_change_password": 1,
                "password_changed_at": 1,
                "token_version": 1,
                "phone": 1,
                "avatar_url": 1,
            },
        )
        if not user or not user["is_active"]:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="User account is inactive or no longer exists.",
            )
        if int(payload.get("ver", 0)) != int(user["token_version"]):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Session has been revoked. Please sign in again.",
                headers={"WWW-Authenticate": "Bearer"},
            )
        if user["role"] == "STUDENT":
            user["student_profile"] = db.find_one("students", {"user_id": user_id})
        elif user["role"] in ("FACULTY", "HOD", "PLACEMENT_COORDINATOR"):
            user["faculty_profile"] = db.find_one("faculty", {"user_id": user_id})

    user["must_change_password"] = bool(user["must_change_password"])
    if user["must_change_password"]:
        path = request.url.path.rstrip("/")
        if not any(path.endswith(suffix) for suffix in _PASSWORD_CHANGE_ALLOWED_SUFFIXES):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=(
                    "Password change required before accessing this resource. "
                    "Use POST /api/v1/auth/change-password with the temporary password."
                ),
                headers={"X-Password-Change-Required": "true"},
            )
    return user


def require_roles(*allowed_roles: str) -> Callable[..., dict[str, Any]]:
    def _checker(user: dict[str, Any] = Depends(get_current_user)) -> dict[str, Any]:
        if user["role"] not in allowed_roles:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Access denied. Required role(s): {', '.join(allowed_roles)}.",
            )
        return user

    return _checker
