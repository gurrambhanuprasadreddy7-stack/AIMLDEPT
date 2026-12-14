"""FastAPI authentication and Role-Based Access Control (RBAC) dependencies."""
from __future__ import annotations

from typing import Any, Callable

from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.core.security import decode_token
from app.database.db import db_session, row_to_dict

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
    with db_session() as conn:
        user = row_to_dict(
            conn.execute(
                """
                SELECT id, email, username, full_name, role, is_active,
                       must_change_password, password_changed_at, token_version,
                       phone, avatar_url
                FROM users WHERE id = ?
                """,
                (user_id,),
            ).fetchone()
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
            student = row_to_dict(
                conn.execute("SELECT * FROM students WHERE user_id = ?", (user_id,)).fetchone()
            )
            user["student_profile"] = student
        elif user["role"] in ("FACULTY", "HOD", "PLACEMENT_COORDINATOR"):
            fac = row_to_dict(
                conn.execute("SELECT * FROM faculty WHERE user_id = ?", (user_id,)).fetchone()
            )
            user["faculty_profile"] = fac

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
