"""Health, system status, and initial admin provisioning routes."""

from __future__ import annotations

import secrets
from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, EmailStr, Field

from app.core.audit import write_audit_log
from app.core.auth import AuthenticatedUser, get_current_user
from app.core.clock import Clock
from app.core.config import get_settings
from app.services.ai_service import ai_service
from app.services.scheduler import attendance_scheduler
from app.supabase.client import SupabaseError, supabase_client

router = APIRouter(tags=["System & Auth"])


class ProvisionAdminRequest(BaseModel):
    setup_token: str = Field(..., min_length=8)
    email: EmailStr
    password: str = Field(..., min_length=10)
    full_name: str = Field(..., min_length=2)


@router.get("/health")
async def health() -> dict[str, Any]:
    settings = get_settings()
    clk = Clock(tz_name=settings.app_timezone)
    supa = await supabase_client.health_check()
    return {
        "app": settings.app_name,
        "status": "ok",
        "timezone": settings.app_timezone,
        "server_time": clk.now().isoformat(),
        "supabase": supa,
        "ai_engine": ai_service.status(),
        "scheduler": {
            "enabled": settings.timetable_scheduler_enabled,
            "last_tick_at": attendance_scheduler.last_tick_at,
            "last_status": attendance_scheduler.last_status,
        },
    }


@router.get("/auth/me")
async def get_me(user: AuthenticatedUser = Depends(get_current_user)) -> dict[str, Any]:
    return {
        "id": user.id,
        "email": user.email,
        "full_name": user.full_name,
        "role": user.role,
        "faculty_id": user.faculty_id,
        "student_id": user.student_id,
        "class_section_id": user.class_section_id,
        "subgroup_id": user.subgroup_id,
        "subgroup_code": user.subgroup_code,
    }


@router.post("/auth/provision-initial-admin")
async def provision_initial_admin(body: ProvisionAdminRequest) -> dict[str, Any]:
    """Securely provision the very first Administrator account.

    Guarded by INITIAL_ADMIN_SETUP_TOKEN from server .env AND disabled once
    any admin profile exists in Supabase.
    """
    settings = get_settings()
    if not settings.initial_admin_setup_token or settings.initial_admin_setup_token == "CHANGE_ME_BEFORE_FIRST_PROVISION":
        raise HTTPException(status_code=403, detail="INITIAL_ADMIN_SETUP_TOKEN is not configured securely in .env")
    if not secrets.compare_digest(body.setup_token, settings.initial_admin_setup_token):
        raise HTTPException(status_code=403, detail="Invalid setup token")
    if not supabase_client.has_service_role:
        raise HTTPException(status_code=503, detail="SUPABASE_SERVICE_ROLE_KEY is required")

    try:
        existing_admins = await supabase_client.select(
            "profiles",
            select="id",
            filters={"role": "eq.admin"},
            limit=1,
            use_service_role=True,
        )
        if existing_admins:
            raise HTTPException(
                status_code=409,
                detail="An administrator already exists. Use an existing admin account to manage users.",
            )

        auth_user = await supabase_client.admin_create_user(
            email=body.email,
            password=body.password,
            full_name=body.full_name,
            role="admin",
            email_confirm=True,
        )
        uid = auth_user["id"]
        await supabase_client.insert(
            "profiles",
            {
                "id": uid,
                "email": body.email,
                "full_name": body.full_name,
                "role": "admin",
                "is_active": True,
            },
            on_conflict="id",
            upsert=True,
            use_service_role=True,
        )
        await write_audit_log(None, "provision_initial_admin", "profiles", uid, {"email": body.email})
        return {"id": uid, "email": body.email, "role": "admin", "status": "created"}
    except SupabaseError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc
