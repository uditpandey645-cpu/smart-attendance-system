"""Official Timetable API, live active-lecture detection, overlap validation, and CSV/JSON import/export."""

from __future__ import annotations

import csv
import io
import json
from typing import Any

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile
from fastapi.responses import Response
from pydantic import BaseModel, Field

from app.core.audit import write_audit_log
from app.core.auth import AuthenticatedUser, get_current_user, require_admin
from app.core.clock import Clock, parse_iso_to_tz
from app.core.config import get_settings
from app.services.timetable_engine import (
    resolve_active_lecture,
    validate_no_overlap,
)
from app.supabase.client import SupabaseError, supabase_client

router = APIRouter(prefix="/timetable", tags=["Timetable"])


class ActivityPayload(BaseModel):
    timetable_id: str
    day_of_week: int = Field(..., ge=1, le=7)
    period_start: int = Field(..., ge=0, le=12)
    period_end: int = Field(..., ge=0, le=12)
    start_time: str
    end_time: str
    activity_type: str
    activity_name: str
    subject_id: str | None = None
    subject_code: str | None = None
    faculty_id: str | None = None
    subgroup_id: str | None = None
    subgroup_code: str | None = None
    classroom: str | None = "CR 304"
    continuous_group_key: str | None = None
    is_continuous: bool = False
    duration_minutes: int = 50
    attendance_enabled: bool = True
    observation_interval_minutes: int = 5
    expected_observations: int = 10
    notes: str | None = None


@router.get("")
async def get_active_timetable(
    class_section_id: str | None = Query(default=None),
    user: AuthenticatedUser = Depends(get_current_user),
) -> dict[str, Any]:
    try:
        filters: dict[str, Any] = {"is_active": "eq.true"}
        if class_section_id:
            filters["class_section_id"] = f"eq.{class_section_id}"
        elif user.role == "student" and user.class_section_id:
            filters["class_section_id"] = f"eq.{user.class_section_id}"

        tts = await supabase_client.select(
            "timetable",
            select="*,class_sections(display_name,branch,semester,batch,default_room),academic_sessions(name)",
            filters=filters,
            order="version.desc",
            limit=1,
            use_service_role=True,
        )
        if not tts:
            return {"timetable": None, "activities": []}
        tt = tts[0]
        acts = await supabase_client.select(
            "timetable_activities",
            select="*,faculty(id,full_name),subjects(id,code,name),student_subgroups(id,code,name)",
            filters={"timetable_id": f"eq.{tt['id']}", "is_active": "eq.true"},
            order="day_of_week.asc,start_time.asc,subgroup_code.asc",
            use_service_role=True,
        )
        return {"timetable": tt, "activities": acts}
    except SupabaseError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc


@router.get("/active-lecture")
async def get_active_lecture(
    subgroup: str | None = Query(default=None),
    at: str | None = Query(default=None, description="Optional ISO timestamp override for verification"),
    class_section_id: str | None = Query(default=None),
    user: AuthenticatedUser = Depends(get_current_user),
) -> dict[str, Any]:
    settings = get_settings()
    try:
        filters: dict[str, Any] = {"is_active": "eq.true"}
        if class_section_id:
            filters["class_section_id"] = f"eq.{class_section_id}"
        elif user.role == "student" and user.class_section_id:
            filters["class_section_id"] = f"eq.{user.class_section_id}"

        tts = await supabase_client.select("timetable", filters=filters, order="version.desc", limit=1, use_service_role=True)
        if not tts:
            return resolve_active_lecture([], tz_name=settings.app_timezone).to_dict()
        tt = tts[0]
        acts = await supabase_client.select(
            "timetable_activities",
            select="*,faculty(full_name),subjects(code,name)",
            filters={"timetable_id": f"eq.{tt['id']}", "is_active": "eq.true"},
            use_service_role=True,
        )
        for a in acts:
            a["class_section_id"] = tt["class_section_id"]

        effective_subgroup = subgroup or (user.subgroup_code if user.role == "student" else None)
        now_dt = parse_iso_to_tz(at, tz_name=tt.get("timezone") or settings.app_timezone) if at else None

        res = resolve_active_lecture(
            acts,
            now=now_dt,
            subgroup_code=effective_subgroup,
            require_subgroup_for_parallel=(user.role == "student"),
            default_room=tt.get("default_room") or "CR 304",
            tz_name=tt.get("timezone") or settings.app_timezone,
        )
        data = res.to_dict()
        data["timetable_name"] = tt.get("name")
        data["effective_from"] = tt.get("effective_from")
        data["subgroup_context"] = effective_subgroup
        return data
    except SupabaseError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc


@router.post("/activities")
async def create_activity(body: ActivityPayload, user: AuthenticatedUser = Depends(require_admin)) -> dict[str, Any]:
    existing = await supabase_client.select(
        "timetable_activities",
        filters={"timetable_id": f"eq.{body.timetable_id}", "is_active": "eq.true"},
        use_service_role=True,
    )
    ok, err = validate_no_overlap(existing, body.model_dump())
    if not ok:
        raise HTTPException(status_code=409, detail=err)
    try:
        row = (await supabase_client.insert("timetable_activities", body.model_dump(), use_service_role=True))[0]
        await write_audit_log(user, "create_timetable_activity", "timetable_activities", row["id"], {"name": body.activity_name})
        await supabase_client.insert(
            "notifications",
            {
                "target_role": "all",
                "category": "timetable_change",
                "severity": "info",
                "title": "Timetable Updated",
                "message": f"Added {body.activity_name} ({body.start_time}–{body.end_time}).",
                "link": "/timetable",
            },
            use_service_role=True,
        )
        return row
    except SupabaseError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc


@router.patch("/activities/{activity_id}")
async def update_activity(activity_id: str, body: dict[str, Any], user: AuthenticatedUser = Depends(require_admin)) -> dict[str, Any]:
    current_rows = await supabase_client.select(
        "timetable_activities",
        filters={"id": f"eq.{activity_id}"},
        limit=1,
        use_service_role=True,
    )
    if not current_rows:
        raise HTTPException(status_code=404, detail="Timetable activity not found")
    current = current_rows[0]

    allowed = {
        "day_of_week", "period_start", "period_end", "start_time", "end_time",
        "activity_type", "activity_name", "subject_id", "subject_code", "faculty_id",
        "subgroup_id", "subgroup_code", "classroom", "continuous_group_key",
        "is_continuous", "duration_minutes", "attendance_enabled",
        "observation_interval_minutes", "expected_observations", "notes", "is_active",
    }
    clean = {k: v for k, v in body.items() if k in allowed}
    merged = {**current, **clean}

    existing = await supabase_client.select(
        "timetable_activities",
        filters={"timetable_id": f"eq.{current['timetable_id']}", "is_active": "eq.true"},
        use_service_role=True,
    )
    ok, err = validate_no_overlap(existing, merged, ignore_id=activity_id)
    if not ok:
        raise HTTPException(status_code=409, detail=err)

    rows = await supabase_client.update("timetable_activities", {"id": f"eq.{activity_id}"}, clean, use_service_role=True)
    await write_audit_log(user, "update_timetable_activity", "timetable_activities", activity_id, clean)
    return rows[0]


@router.delete("/activities/{activity_id}")
async def delete_activity(activity_id: str, user: AuthenticatedUser = Depends(require_admin)) -> dict[str, Any]:
    rows = await supabase_client.delete("timetable_activities", {"id": f"eq.{activity_id}"}, use_service_role=True)
    if not rows:
        raise HTTPException(status_code=404, detail="Timetable activity not found")
    await write_audit_log(user, "delete_timetable_activity", "timetable_activities", activity_id)
    return {"deleted": True, "id": activity_id}


@router.get("/export/{fmt}")
async def export_timetable(fmt: str, user: AuthenticatedUser = Depends(get_current_user)) -> Response:
    tts = await supabase_client.select("timetable", filters={"is_active": "eq.true"}, order="version.desc", limit=1, use_service_role=True)
    if not tts:
        raise HTTPException(status_code=404, detail="No active timetable found")
    acts = await supabase_client.select(
        "timetable_activities",
        select="day_of_week,period_start,period_end,start_time,end_time,activity_type,activity_name,subject_code,subgroup_code,classroom,is_continuous,duration_minutes,attendance_enabled,observation_interval_minutes,faculty(full_name)",
        filters={"timetable_id": f"eq.{tts[0]['id']}", "is_active": "eq.true"},
        order="day_of_week.asc,start_time.asc",
        use_service_role=True,
    )
    if fmt.lower() == "json":
        return Response(
            content=json.dumps({"timetable": tts[0], "activities": acts}, indent=2),
            media_type="application/json",
            headers={"Content-Disposition": 'attachment; filename="presentx_timetable.json"'},
        )
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["day_of_week", "period_start", "period_end", "start_time", "end_time", "activity_type", "activity_name", "subject_code", "faculty_name", "subgroup_code", "classroom", "is_continuous", "duration_minutes", "attendance_enabled"])
    for a in acts:
        fac = a.get("faculty", {}).get("full_name", "") if isinstance(a.get("faculty"), dict) else ""
        w.writerow([
            a["day_of_week"], a["period_start"], a["period_end"], a["start_time"], a["end_time"],
            a["activity_type"], a["activity_name"], a.get("subject_code") or "", fac,
            a.get("subgroup_code") or "", a.get("classroom") or "", a["is_continuous"],
            a["duration_minutes"], a["attendance_enabled"],
        ])
    return Response(
        content=buf.getvalue(),
        media_type="text/csv",
        headers={"Content-Disposition": 'attachment; filename="presentx_timetable.csv"'},
    )
