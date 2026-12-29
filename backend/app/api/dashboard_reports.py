"""Dashboard analytics, reports, CSV/PDF exports, notifications, and settings routes."""

from __future__ import annotations

import asyncio
import csv
import io
from collections import defaultdict
from datetime import datetime, timezone
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import Response
from pydantic import BaseModel

from app.core.audit import write_audit_log
from app.core.auth import AuthenticatedUser, get_current_user, require_admin, require_admin_or_faculty
from app.core.clock import Clock
from app.core.config import get_settings
from app.services.timetable_engine import resolve_active_lecture
from app.supabase.client import SupabaseError, supabase_client

router = APIRouter(tags=["Dashboard, Reports & Settings"])


@router.get("/dashboard/summary")
async def dashboard_summary(user: AuthenticatedUser = Depends(get_current_user)) -> dict[str, Any]:
    """Return real aggregated dashboard metrics from Supabase. Zero fake numbers."""
    settings = get_settings()
    clk = Clock(tz_name=settings.app_timezone)
    today_iso = clk.now().date().isoformat()
    try:
        students, faculty, cameras, exam_sessions, sessions, tts = await asyncio.gather(
            supabase_client.select("students", select="id,status,subgroup_id", use_service_role=True),
            supabase_client.select("faculty", select="id,status", use_service_role=True),
            supabase_client.select("cameras", select="id,status", use_service_role=True),
            supabase_client.select("examination_sessions", select="id,status", filters={"status": "eq.monitoring"}, use_service_role=True),
            supabase_client.select(
                "attendance_sessions",
                select="id,session_date,subject_code,activity_name,present_count,absent_count,total_enrolled,status",
                order="session_date.desc",
                limit=200,
                use_service_role=True,
            ),
            supabase_client.select("timetable", filters={"is_active": "eq.true"}, order="version.desc", limit=1, use_service_role=True),
        )
        # Active timetable
        tts = await supabase_client.select("timetable", filters={"is_active": "eq.true"}, order="version.desc", limit=1, use_service_role=True)
        active_lecture = None
        today_classes = 0
        if tts:
            tt = tts[0]
            acts = await supabase_client.select(
                "timetable_activities",
                select="*,faculty(full_name),subjects(code,name)",
                filters={"timetable_id": f"eq.{tt['id']}", "is_active": "eq.true"},
                use_service_role=True,
            )
            dow = clk.now().isoweekday()
            today_classes = sum(
                1 for a in acts
                if int(a["day_of_week"]) == dow and a["activity_type"] not in ("lunch", "niwd")
            )
            active_lecture = resolve_active_lecture(
                acts,
                now=clk.now(),
                clock=clk,
                subgroup_code=user.subgroup_code if user.role == "student" else None,
                require_subgroup_for_parallel=(user.role == "student"),
                default_room=tt.get("default_room") or "CR 304",
            ).to_dict()

        today_sessions = [s for s in sessions if s["session_date"] == today_iso]
        today_present = sum(int(s.get("present_count") or 0) for s in today_sessions)
        today_total = sum(int(s.get("total_enrolled") or 0) for s in today_sessions)
        today_att_pct = round((today_present / today_total) * 100.0, 1) if today_total > 0 else 0.0

        all_present = sum(int(s.get("present_count") or 0) for s in sessions)
        all_total = sum(int(s.get("total_enrolled") or 0) for s in sessions)
        avg_att_pct = round((all_present / all_total) * 100.0, 1) if all_total > 0 else 0.0

        # Subject-wise chart aggregation (real DB data)
        subj_buckets: dict[str, dict[str, int]] = defaultdict(lambda: {"present": 0, "total": 0})
        day_buckets: dict[str, dict[str, int]] = defaultdict(lambda: {"present": 0, "total": 0})
        for s in sessions:
            key = s.get("subject_code") or s.get("activity_name") or "Other"
            subj_buckets[key]["present"] += int(s.get("present_count") or 0)
            subj_buckets[key]["total"] += int(s.get("total_enrolled") or 0)
            dkey = s["session_date"]
            day_buckets[dkey]["present"] += int(s.get("present_count") or 0)
            day_buckets[dkey]["total"] += int(s.get("total_enrolled") or 0)

        subject_chart = [
            {
                "subject": k,
                "percentage": round((v["present"] / v["total"]) * 100.0, 1) if v["total"] > 0 else 0.0,
                "present": v["present"],
                "total": v["total"],
            }
            for k, v in sorted(subj_buckets.items())
        ]
        trend_chart = [
            {
                "date": k,
                "percentage": round((v["present"] / v["total"]) * 100.0, 1) if v["total"] > 0 else 0.0,
                "present": v["present"],
                "total": v["total"],
            }
            for k, v in sorted(day_buckets.items())[-14:]
        ]

        return {
            "stats": {
                "total_students": sum(1 for s in students if s.get("status") == "active"),
                "total_faculty": sum(1 for f in faculty if f.get("status") == "active"),
                "todays_classes": today_classes,
                "todays_attendance_percent": today_att_pct,
                "average_attendance_percent": avg_att_pct,
                "active_cameras": sum(1 for c in cameras if c.get("status") in ("online", "streaming")),
                "active_exam_sessions": len(exam_sessions),
            },
            "active_lecture": active_lecture,
            "charts": {
                "subject_wise": subject_chart,
                "daily_trend": trend_chart,
            },
            "recent_sessions": sessions[:6],
        }
    except SupabaseError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc


@router.get("/reports/attendance")
async def attendance_report(
    date_from: str | None = Query(default=None),
    date_to: str | None = Query(default=None),
    subgroup_id: str | None = Query(default=None),
    subject_code: str | None = Query(default=None),
    user: AuthenticatedUser = Depends(get_current_user),
) -> dict[str, Any]:
    try:
        rec_filters: dict[str, Any] = {}
        if user.role == "student":
            if not user.student_id:
                return {"rows": [], "count": 0}
            rec_filters["student_id"] = f"eq.{user.student_id}"

        records = await supabase_client.select(
            "attendance_records",
            select="student_id,status,attendance_percentage,students(id,full_name,roll_number,batch,semester,subgroup_id,student_subgroups(code)),attendance_sessions(session_date,subject_code,activity_name,faculty(full_name))",
            filters=rec_filters,
            limit=5000,
            use_service_role=True,
        )
        agg: dict[str, dict[str, Any]] = {}
        for r in records:
            sess = r.get("attendance_sessions") or {}
            stu = r.get("students") or {}
            s_date = sess.get("session_date") or ""
            if date_from and s_date < date_from:
                continue
            if date_to and s_date > date_to:
                continue
            if subject_code and sess.get("subject_code") != subject_code:
                continue
            if subgroup_id and stu.get("subgroup_id") != subgroup_id:
                continue
            sid = r["student_id"]
            if sid not in agg:
                sg_obj = stu.get("student_subgroups")
                agg[sid] = {
                    "student_id": sid,
                    "full_name": stu.get("full_name", "Unknown"),
                    "roll_number": stu.get("roll_number", ""),
                    "subgroup": sg_obj.get("code") if isinstance(sg_obj, dict) else "Unassigned",
                    "batch": stu.get("batch", ""),
                    "semester": stu.get("semester", ""),
                    "total_lectures": 0,
                    "present_lectures": 0,
                    "absent_lectures": 0,
                    "pending_lectures": 0,
                }
            agg[sid]["total_lectures"] += 1
            st = r.get("status", "pending")
            if st in ("present", "manual_present", "excused"):
                agg[sid]["present_lectures"] += 1
            elif st in ("absent", "manual_absent"):
                agg[sid]["absent_lectures"] += 1
            else:
                agg[sid]["pending_lectures"] += 1

        rows = []
        for row in agg.values():
            denom = row["present_lectures"] + row["absent_lectures"]
            row["attendance_percentage"] = round((row["present_lectures"] / denom) * 100.0, 2) if denom > 0 else 0.0
            rows.append(row)
        rows.sort(key=lambda x: x["roll_number"])
        return {"rows": rows, "count": len(rows)}
    except SupabaseError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc


@router.get("/reports/attendance/export")
async def export_attendance_report(
    fmt: str = Query(default="csv"),
    date_from: str | None = Query(default=None),
    date_to: str | None = Query(default=None),
    subject_code: str | None = Query(default=None),
    user: AuthenticatedUser = Depends(require_admin_or_faculty),
) -> Response:
    data = await attendance_report(date_from=date_from, date_to=date_to, subject_code=subject_code, user=user)
    rows = data["rows"]
    if fmt.lower() == "csv":
        buf = io.StringIO()
        w = csv.writer(buf)
        w.writerow(["Roll Number", "Student Name", "Subgroup", "Total Lectures", "Present", "Absent", "Pending", "Attendance %"])
        for r in rows:
            w.writerow([r["roll_number"], r["full_name"], r["subgroup"], r["total_lectures"], r["present_lectures"], r["absent_lectures"], r["pending_lectures"], r["attendance_percentage"]])
        return Response(
            content=buf.getvalue(),
            media_type="text/csv",
            headers={"Content-Disposition": 'attachment; filename="presentx_attendance_report.csv"'},
        )
    if fmt.lower() == "pdf":
        try:
            from reportlab.lib.pagesizes import letter
            from reportlab.pdfgen import canvas
        except ImportError as exc:
            raise HTTPException(status_code=501, detail="Install reportlab for PDF exports") from exc
        buf_b = io.BytesIO()
        c = canvas.Canvas(buf_b, pagesize=letter)
        c.setFont("Helvetica-Bold", 14)
        c.drawString(40, 750, "PresentX — Attendance Report (ITM Gwalior)")
        c.setFont("Helvetica", 9)
        y = 720
        c.drawString(40, y, "Roll No     Name                           Subgroup  Total  Present  Absent   %")
        y -= 16
        for r in rows[:40]:
            line = f"{r['roll_number']:<11} {r['full_name'][:28]:<30} {r['subgroup']:<9} {r['total_lectures']:<6} {r['present_lectures']:<8} {r['absent_lectures']:<8} {r['attendance_percentage']}%"
            c.drawString(40, y, line)
            y -= 14
            if y < 40:
                c.showPage()
                y = 750
        c.save()
        return Response(
            content=buf_b.getvalue(),
            media_type="application/pdf",
            headers={"Content-Disposition": 'attachment; filename="presentx_attendance_report.pdf"'},
        )
    raise HTTPException(status_code=400, detail="Unsupported format. Use csv or pdf.")


@router.get("/notifications")
async def list_notifications(user: AuthenticatedUser = Depends(get_current_user)) -> list[dict[str, Any]]:
    try:
        rows = await supabase_client.select(
            "notifications",
            order="created_at.desc",
            limit=50,
            use_service_role=True,
        )
        return [
            r for r in rows
            if r.get("recipient_profile_id") == user.id
            or (r.get("recipient_profile_id") is None and r.get("target_role") in ("all", user.role))
            or user.role == "admin"
        ]
    except SupabaseError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc


@router.patch("/notifications/{notification_id}/read")
async def mark_notification_read(notification_id: str, user: AuthenticatedUser = Depends(get_current_user)) -> dict[str, Any]:
    existing = await supabase_client.select(
        "notifications",
        filters={"id": f"eq.{notification_id}"},
        limit=1,
        use_service_role=True,
    )
    if not existing:
        raise HTTPException(status_code=404, detail="Notification not found")
    notif = existing[0]
    allowed = (
        user.role == "admin"
        or notif.get("recipient_profile_id") == user.id
        or (notif.get("recipient_profile_id") is None and notif.get("target_role") in ("all", user.role))
    )
    if not allowed:
        raise HTTPException(status_code=403, detail="Not authorized to modify this notification")
    rows = await supabase_client.update(
        "notifications",
        {"id": f"eq.{notification_id}"},
        {"is_read": True, "read_at": datetime.now(timezone.utc).isoformat()},
        use_service_role=True,
    )
    return rows[0]


@router.get("/settings")
async def list_settings(user: AuthenticatedUser = Depends(get_current_user)) -> list[dict[str, Any]]:
    filters = None if user.role == "admin" else {"is_public": "eq.true"}
    return await supabase_client.select("application_settings", filters=filters, order="category.asc,key.asc", use_service_role=True)


class SettingUpdate(BaseModel):
    value: dict[str, Any]


@router.patch("/settings/{key}")
async def update_setting(key: str, body: SettingUpdate, user: AuthenticatedUser = Depends(require_admin)) -> dict[str, Any]:
    rows = await supabase_client.update(
        "application_settings",
        {"key": f"eq.{key}"},
        {"value": body.value, "updated_by": user.id},
        use_service_role=True,
    )
    if not rows:
        raise HTTPException(status_code=404, detail="Setting key not found")
    await write_audit_log(user, "update_setting", "application_settings", key, body.value)
    return rows[0]


@router.get("/audit-logs")
async def list_audit_logs(limit: int = Query(default=100, le=500), user: AuthenticatedUser = Depends(require_admin)) -> list[dict[str, Any]]:
    return await supabase_client.select("audit_logs", order="created_at.desc", limit=limit, use_service_role=True)
