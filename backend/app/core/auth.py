"""Authentication & RBAC FastAPI dependencies.

Strictly validates JWT via Supabase Auth and loads the authoritative role from
`public.profiles`. Never trusts a role supplied directly by the frontend.
"""

from __future__ import annotations

import hashlib
import time
from dataclasses import dataclass
from typing import Callable

from fastapi import Depends, Header, HTTPException, status

from app.supabase.client import SupabaseError, current_user_jwt, supabase_client

# Short-TTL cache keyed by SHA-256 of the validated JWT (never stores raw token).
# Eliminates 2 redundant roundtrips to Supabase eu-west-1 on every dashboard click!
_AUTH_CACHE: dict[str, tuple[float, "AuthenticatedUser"]] = {}
_AUTH_CACHE_TTL_SECONDS = 45.0


@dataclass
class AuthenticatedUser:
    id: str
    email: str
    full_name: str
    role: str  # admin | faculty | student
    access_token: str
    faculty_id: str | None = None
    student_id: str | None = None
    class_section_id: str | None = None
    subgroup_id: str | None = None
    subgroup_code: str | None = None


async def get_current_user(
    authorization: str | None = Header(default=None, alias="Authorization"),
) -> AuthenticatedUser:
    if not authorization or not authorization.lower().startswith("bearer "):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing or invalid Authorization Bearer token",
        )
    token = authorization.split(" ", 1)[1].strip()
    if not token:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Empty bearer token")

    token_hash = hashlib.sha256(token.encode("utf-8")).hexdigest()
    now_mono = time.monotonic()
    cached = _AUTH_CACHE.get(token_hash)
    if cached and (now_mono - cached[0]) < _AUTH_CACHE_TTL_SECONDS:
        current_user_jwt.set(token)
        return cached[1]

    try:
        auth_user = await supabase_client.get_auth_user(token)
        current_user_jwt.set(token)
        user_id = auth_user["id"]
        profiles = await supabase_client.select(
            "profiles",
            filters={"id": f"eq.{user_id}"},
            limit=1,
            use_service_role=False,
            user_jwt=token,
        )
    except SupabaseError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc

    if not profiles or not profiles[0].get("is_active", False):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="User profile not found or inactive",
        )

    prof = profiles[0]
    role = prof["role"]
    user = AuthenticatedUser(
        id=user_id,
        email=prof["email"],
        full_name=prof["full_name"],
        role=role,
        access_token=token,
    )

    # Hydrate linked faculty / student context under caller JWT + RLS
    if role == "faculty":
        fac_rows = await supabase_client.select(
            "faculty",
            select="id",
            filters={"profile_id": f"eq.{user_id}"},
            limit=1,
            use_service_role=False,
            user_jwt=token,
        )
        if fac_rows:
            user.faculty_id = fac_rows[0]["id"]
    elif role == "student":
        stu_rows = await supabase_client.select(
            "students",
            select="id,class_section_id,subgroup_id,student_subgroups(code)",
            filters={"profile_id": f"eq.{user_id}"},
            limit=1,
            use_service_role=False,
            user_jwt=token,
        )
        if stu_rows:
            row = stu_rows[0]
            user.student_id = row["id"]
            user.class_section_id = row.get("class_section_id")
            user.subgroup_id = row.get("subgroup_id")
            sg = row.get("student_subgroups")
            if isinstance(sg, dict):
                user.subgroup_code = sg.get("code")

    if len(_AUTH_CACHE) > 256:
        _AUTH_CACHE.clear()
    _AUTH_CACHE[token_hash] = (now_mono, user)
    return user


def require_roles(*allowed_roles: str) -> Callable:
    async def _checker(user: AuthenticatedUser = Depends(get_current_user)) -> AuthenticatedUser:
        if user.role not in allowed_roles:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Insufficient permissions. Required role: {', '.join(allowed_roles)}",
            )
        return user

    return _checker


require_admin = require_roles("admin")
require_admin_or_faculty = require_roles("admin", "faculty")
