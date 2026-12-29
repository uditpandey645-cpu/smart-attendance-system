"""Smart Attendance session control, observation triggers, and manual overrides."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile
from pydantic import BaseModel

from app.core.audit import write_audit_log
from app.core.auth import AuthenticatedUser, get_current_user, require_admin_or_faculty
from app.core.clock import Clock
from app.services.attendance_service import (
    create_or_get_session_for_activity,
    recalculate_session_records,
    record_observation,
)
from app.services.timetable_engine import resolve_active_lecture
from app.supabase.client import SupabaseError, supabase_client

router = APIRouter(prefix="/attendance", tags=["Smart Attendance"])


class StartSessionRequest(BaseModel):
    timetable_activity_id: str | None = None
    camera_id: str | None = None
    is_test_mode: bool = False


class ManualCorrectionRequest(BaseModel):
    status: str  # manual_present | manual_absent | excused | present | absent
    reason: str


@router.get("/sessions")
async def list_sessions(
    session_date: str | None = Query(default=None),
    status: str | None = Query(default=None),
    limit: int = Query(default=30, le=200),
    user: AuthenticatedUser = Depends(get_current_user),
) -> list[dict[str, Any]]:
    filters: dict[str, Any] = {}
    if session_date:
        filters["session_date"] = f"eq.{session_date}"
    if status:
        filters["status"] = f"eq.{status}"
    try:
        return await supabase_client.select(
            "attendance_sessions",
            select="*,faculty(full_name),subjects(code,name),cameras(name,classroom,status)",
            filters=filters,
            order="scheduled_start.desc",
            limit=limit,
            user_jwt=user.access_token,
            use_service_role=False,
        )
    except SupabaseError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc


@router.get("/sessions/{session_id}")
async def get_session_detail(session_id: str, user: AuthenticatedUser = Depends(get_current_user)) -> dict[str, Any]:
    try:
        sessions = await supabase_client.select(
            "attendance_sessions",
            select="*,faculty(full_name),subjects(code,name),cameras(name,classroom,status)",
            filters={"id": f"eq.{session_id}"},
            limit=1,
            use_service_role=True,
        )
        if not sessions:
            raise HTTPException(status_code=404, detail="Session not found")

        rec_filters: dict[str, Any] = {"session_id": f"eq.{session_id}"}
        if user.role == "student":
            if not user.student_id:
                return {"session": sessions[0], "records": [], "observations": []}
            rec_filters["student_id"] = f"eq.{user.student_id}"

        records = await supabase_client.select(
            "attendance_records",
            select="*,students(id,full_name,roll_number,enrollment_number,photo_storage_path,student_subgroups(code))",
            filters=rec_filters,
            order="created_at.asc",
            use_service_role=True,
        )
        observations = await supabase_client.select(
            "attendance_observations",
            filters={"session_id": f"eq.{session_id}"},
            order="observation_number.desc",
            use_service_role=True,
        )
        return {"session": sessions[0], "records": records, "observations": observations}
    except SupabaseError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc


@router.post("/sessions/start")
async def start_session(body: StartSessionRequest, user: AuthenticatedUser = Depends(require_admin_or_faculty)) -> dict[str, Any]:
    clk = Clock()
    now = clk.now()
    try:
        if body.timetable_activity_id:
            acts = await supabase_client.select(
                "timetable_activities",
                select="*,timetable(class_section_id,default_room)",
                filters={"id": f"eq.{body.timetable_activity_id}"},
                limit=1,
                use_service_role=True,
            )
            if not acts:
                raise HTTPException(status_code=404, detail="Timetable activity not found")
            act = acts[0]
            tt = act.get("timetable") or {}
            session, created = await create_or_get_session_for_activity(
                act,
                session_date=now.date(),
                class_section_id=tt["class_section_id"],
                auto_created=False,
                camera_id=body.camera_id,
                is_test_mode=body.is_test_mode,
                default_room=tt.get("default_room") or "CR 304",
            )
            await write_audit_log(user, "start_attendance_session", "attendance_sessions", session["id"], {"created": created})
            return {"session": session, "created_new": created}

        # Auto-detect current active lecture from timetable
        tts = await supabase_client.select("timetable", filters={"is_active": "eq.true"}, order="version.desc", limit=1, use_service_role=True)
        if not tts:
            raise HTTPException(status_code=404, detail="No active timetable found")
        tt = tts[0]
        acts = await supabase_client.select(
            "timetable_activities",
            filters={"timetable_id": f"eq.{tt['id']}", "is_active": "eq.true"},
            use_service_role=True,
        )
        for a in acts:
            a["class_section_id"] = tt["class_section_id"]
        res = resolve_active_lecture(acts, now=now, clock=clk, default_room=tt.get("default_room") or "CR 304")
        if res.status != "in_progress" or not res.attendance_enabled:
            raise HTTPException(status_code=409, detail=f"Cannot start session now: {res.label}")
        started = []
        for act in res.active_activities:
            s, created = await create_or_get_session_for_activity(
                act,
                session_date=now.date(),
                class_section_id=tt["class_section_id"],
                auto_created=False,
                camera_id=body.camera_id,
                is_test_mode=body.is_test_mode,
                default_room=tt.get("default_room") or "CR 304",
            )
            started.append({"session": s, "created_new": created})
        return {"sessions": started}
    except (ValueError, SupabaseError) as exc:
        code = exc.status_code if isinstance(exc, SupabaseError) else 400
        raise HTTPException(status_code=code, detail=str(exc)) from exc


@router.post("/sessions/{session_id}/action/{action}")
async def control_session(
    session_id: str,
    action: str,
    user: AuthenticatedUser = Depends(require_admin_or_faculty),
) -> dict[str, Any]:
    now_iso = datetime.now(timezone.utc).isoformat()
    try:
        if action == "pause":
            rows = await supabase_client.update("attendance_sessions", {"id": f"eq.{session_id}"}, {"status": "paused"}, use_service_role=True)
        elif action == "resume":
            rows = await supabase_client.update("attendance_sessions", {"id": f"eq.{session_id}"}, {"status": "active"}, use_service_role=True)
        elif action == "stop":
            rows = await supabase_client.update(
                "attendance_sessions",
                {"id": f"eq.{session_id}"},
                {"status": "completed", "actual_ended_at": now_iso},
                use_service_role=True,
            )
        elif action == "finalize":
            updated = await recalculate_session_records(session_id, finalize=True)
            await supabase_client.update("attendance_sessions", {"id": f"eq.{session_id}"}, {"finalized_by": user.id}, use_service_role=True)
            await write_audit_log(user, "finalize_attendance_session", "attendance_sessions", session_id)
            return updated
        else:
            raise HTTPException(status_code=400, detail="Invalid action. Use pause, resume, stop, or finalize.")
        if not rows:
            raise HTTPException(status_code=404, detail="Session not found")
        await write_audit_log(user, f"session_{action}", "attendance_sessions", session_id)
        return rows[0]
    except SupabaseError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc


@router.post("/sessions/{session_id}/observe")
async def trigger_observation(
    session_id: str,
    frame: UploadFile | None = File(default=None),
    user: AuthenticatedUser = Depends(require_admin_or_faculty),
) -> dict[str, Any]:
    frame_bytes = await frame.read() if frame else None
    try:
        obs = await record_observation(session_id, frame_bytes=frame_bytes)
        return obs
    except SupabaseError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc


@router.patch("/records/{record_id}/override")
async def manual_override_record(
    record_id: str,
    body: ManualCorrectionRequest,
    user: AuthenticatedUser = Depends(require_admin_or_faculty),
) -> dict[str, Any]:
    allowed = {"manual_present", "manual_absent", "excused", "present", "absent"}
    if body.status not in allowed:
        raise HTTPException(status_code=400, detail=f"Status must be one of {sorted(allowed)}")
    try:
        rows = await supabase_client.update(
            "attendance_records",
            {"id": f"eq.{record_id}"},
            {
                "status": body.status,
                "is_manual_override": True,
                "override_reason": body.reason.strip(),
                "override_by": user.id,
                "override_at": datetime.now(timezone.utc).isoformat(),
            },
            use_service_role=True,
        )
        if not rows:
            raise HTTPException(status_code=404, detail="Attendance record not found")
        await recalculate_session_records(rows[0]["session_id"], finalize=False)
        await write_audit_log(user, "manual_attendance_override", "attendance_records", record_id, body.model_dump())
        return rows[0]
    except SupabaseError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc
