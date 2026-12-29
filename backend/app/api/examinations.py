"""Examination monitoring routes (head-pose, gaze, phone detection & faculty review)."""

from __future__ import annotations

import asyncio
import logging
import time
from datetime import datetime, timezone
from typing import Any

import cv2
import numpy as np
from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile
from pydantic import BaseModel

from app.core.audit import write_audit_log
from app.core.auth import AuthenticatedUser, require_admin, require_admin_or_faculty
from app.services.ai_service import ai_service
from app.supabase.client import SupabaseError, supabase_client

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/examinations", tags=["Examination Monitoring"])

ALLOWED_FRAME_TYPES = {"image/jpeg", "image/png", "image/webp"}
MAX_FRAME_BYTES = 10 * 1024 * 1024

# In-memory cache of active session metadata to eliminate redundant DB lookups per frame
_SESSION_CACHE: dict[str, tuple[float, dict[str, Any]]] = {}
_SESSION_CACHE_TTL = 15.0


class ExaminationCreate(BaseModel):
    department_id: str
    academic_session_id: str
    class_section_id: str | None = None
    subject_id: str | None = None
    invigilator_id: str | None = None
    title: str
    exam_type: str = "mid_sem"
    exam_date: str
    start_time: str
    end_time: str
    classroom: str
    instructions: str | None = None


class StartExamSessionRequest(BaseModel):
    examination_id: str
    camera_id: str | None = None
    is_test_mode: bool = False
    yaw_threshold: float = 20.0
    pitch_down_threshold: float = 14.0
    sustained_seconds: float = 2.0
    cooldown_seconds: float = 12.0


class AlertReviewRequest(BaseModel):
    review_status: str  # reviewed | dismissed | flagged_for_followup | pending
    review_notes: str | None = None


class CameraInterruptedRequest(BaseModel):
    reason: str = "Camera feed disconnected or permission revoked during monitoring."


@router.get("")
async def list_examinations(user: AuthenticatedUser = Depends(require_admin_or_faculty)) -> list[dict[str, Any]]:
    try:
        return await supabase_client.select(
            "examinations",
            select="*,subjects(code,name),faculty(full_name),departments(code,name)",
            order="exam_date.desc,start_time.desc",
            use_service_role=True,
        )
    except SupabaseError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc


@router.post("")
async def create_examination(body: ExaminationCreate, user: AuthenticatedUser = Depends(require_admin)) -> dict[str, Any]:
    payload = body.model_dump()
    payload["created_by"] = user.id
    try:
        row = (await supabase_client.insert("examinations", payload, use_service_role=True))[0]
        await write_audit_log(user, "create_examination", "examinations", row["id"], {"title": body.title})
        return row
    except SupabaseError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc


@router.get("/sessions")
async def list_exam_sessions(user: AuthenticatedUser = Depends(require_admin_or_faculty)) -> list[dict[str, Any]]:
    try:
        return await supabase_client.select(
            "examination_sessions",
            select="*,examinations(title,exam_type,exam_date,subjects(code,name)),faculty(full_name),cameras(name,classroom,status)",
            order="created_at.desc",
            limit=50,
            use_service_role=True,
        )
    except SupabaseError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc


@router.post("/sessions/start")
async def start_exam_session(body: StartExamSessionRequest, user: AuthenticatedUser = Depends(require_admin_or_faculty)) -> dict[str, Any]:
    try:
        exams = await supabase_client.select("examinations", filters={"id": f"eq.{body.examination_id}"}, limit=1, use_service_role=True)
        if not exams:
            raise HTTPException(status_code=404, detail="Examination not found")
        exam = exams[0]
        row = (
            await supabase_client.insert(
                "examination_sessions",
                {
                    "examination_id": exam["id"],
                    "camera_id": body.camera_id,
                    "invigilator_id": exam.get("invigilator_id"),
                    "classroom": exam["classroom"],
                    "started_at": datetime.now(timezone.utc).isoformat(),
                    "status": "monitoring",
                    "video_recording_enabled": False,
                    "yaw_threshold": body.yaw_threshold,
                    "pitch_up_threshold": 18.0,
                    "pitch_down_threshold": body.pitch_down_threshold,
                    "sustained_seconds": body.sustained_seconds,
                    "cooldown_seconds": body.cooldown_seconds,
                    "is_test_mode": body.is_test_mode,
                },
                use_service_role=True,
            )
        )[0]
        ai_service.reset_exam_monitor(row["id"])
        _SESSION_CACHE[row["id"]] = (time.monotonic(), row)
        await asyncio.gather(
            supabase_client.update("examinations", {"id": f"eq.{exam['id']}"}, {"status": "active"}, use_service_role=True),
            write_audit_log(user, "start_exam_monitoring", "examination_sessions", row["id"]),
        )
        return row
    except SupabaseError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc


@router.post("/sessions/{session_id}/stop")
async def stop_exam_session(session_id: str, user: AuthenticatedUser = Depends(require_admin_or_faculty)) -> dict[str, Any]:
    rows = await supabase_client.update(
        "examination_sessions",
        {"id": f"eq.{session_id}"},
        {"status": "completed", "ended_at": datetime.now(timezone.utc).isoformat()},
        use_service_role=True,
    )
    if not rows:
        raise HTTPException(status_code=404, detail="Exam session not found")
    _SESSION_CACHE.pop(session_id, None)
    ai_service.reset_exam_monitor(session_id)
    await write_audit_log(user, "stop_exam_monitoring", "examination_sessions", session_id)
    return rows[0]


@router.post("/sessions/{session_id}/camera-interrupted")
async def report_camera_interrupted(
    session_id: str,
    body: CameraInterruptedRequest,
    user: AuthenticatedUser = Depends(require_admin_or_faculty),
) -> dict[str, Any]:
    alert = (
        await supabase_client.insert(
            "examination_alerts",
            {
                "exam_session_id": session_id,
                "alert_category": "camera_interrupted",
                "orientation": "camera_disabled",
                "severity": "high",
                "confidence": 1.0,
                "duration_seconds": 0.0,
                "review_status": "pending",
                "review_notes": body.reason,
            },
            use_service_role=True,
        )
    )[0]
    return alert


@router.post("/sessions/{session_id}/analyze-frame")
async def analyze_exam_frame(
    session_id: str,
    frame: UploadFile = File(...),
    run_phone_detection: bool = Form(default=True),
    yaw_threshold: float = Form(default=20.0),
    pitch_down_threshold: float = Form(default=14.0),
    phone_confidence: float = Form(default=0.38),
    sustained_seconds: float = Form(default=2.0),
    cooldown_seconds: float = Form(default=12.0),
    save_evidence: bool = Form(default=True),
    user: AuthenticatedUser = Depends(require_admin_or_faculty),
) -> dict[str, Any]:
    """Analyze a single examination frame for head-pose, gaze, movement, faces & mobile phones."""
    if frame.content_type and frame.content_type not in ALLOWED_FRAME_TYPES:
        raise HTTPException(status_code=400, detail=f"Unsupported frame type '{frame.content_type}'. Use JPEG, PNG, or WebP.")
    raw = await frame.read()
    if len(raw) > MAX_FRAME_BYTES:
        raise HTTPException(status_code=413, detail="Frame image exceeds 10 MB maximum size.")
    arr = np.frombuffer(raw, dtype=np.uint8)
    img = cv2.imdecode(arr, cv2.IMREAD_COLOR)
    if img is None:
        raise HTTPException(status_code=400, detail="Invalid frame image")

    # Cached session lookup so rapid frame polling never hammers Supabase
    now_mono = time.monotonic()
    cached = _SESSION_CACHE.get(session_id)
    if cached and (now_mono - cached[0]) < _SESSION_CACHE_TTL:
        sess = cached[1]
    else:
        sessions = await supabase_client.select(
            "examination_sessions",
            filters={"id": f"eq.{session_id}"},
            limit=1,
            use_service_role=True,
        )
        if not sessions:
            raise HTTPException(status_code=404, detail="Exam session not found")
        sess = sessions[0]
        _SESSION_CACHE[session_id] = (now_mono, sess)

    result = ai_service.analyze_examination_frame(
        img,
        exam_session_id=session_id,
        run_phone_detection=run_phone_detection,
        yaw_threshold=yaw_threshold,
        pitch_down_threshold=pitch_down_threshold,
        phone_confidence=phone_confidence,
        sustained_seconds=sustained_seconds,
        cooldown_seconds=cooldown_seconds,
    )

    pending = result.pop("pending_alerts")
    alerts_created: list[dict[str, Any]] = []

    for a in pending:
        evidence_path: str | None = None
        if save_evidence and a.severity in ("medium", "high"):
            try:
                annotated = img.copy()
                if a.bbox:
                    bx, by, bw, bh = a.bbox
                    color = (0, 0, 255) if a.severity == "high" else (0, 165, 255)
                    cv2.rectangle(annotated, (bx, by), (bx + bw, by + bh), color, 2)
                    cv2.putText(
                        annotated,
                        f"{a.object_label or a.alert_category} ({int(a.confidence * 100)}%)",
                        (bx, max(18, by - 6)),
                        cv2.FONT_HERSHEY_SIMPLEX,
                        0.55,
                        color,
                        2,
                    )
                ok, jpg = cv2.imencode(".jpg", annotated, [int(cv2.IMWRITE_JPEG_QUALITY), 75])
                if ok:
                    evidence_path = f"exam_evidence/{session_id}/{int(time.time() * 1000)}_{a.alert_category}.jpg"
                    await supabase_client.upload_bytes(
                        "examination-evidence",
                        evidence_path,
                        bytes(jpg.tobytes()),
                        content_type="image/jpeg",
                        upsert=True,
                    )
            except Exception as exc:
                logger.debug("Evidence snapshot skipped: %s", exc)
                evidence_path = None

        inserted = (
            await supabase_client.insert(
                "examination_alerts",
                {
                    "exam_session_id": session_id,
                    "alert_category": a.alert_category,
                    "orientation": a.orientation,
                    "yaw": a.yaw,
                    "pitch": a.pitch,
                    "roll": a.roll,
                    "duration_seconds": a.duration_seconds,
                    "confidence": a.confidence,
                    "severity": a.severity,
                    "object_label": a.object_label,
                    "bbox": {"x": a.bbox[0], "y": a.bbox[1], "w": a.bbox[2], "h": a.bbox[3]} if a.bbox else None,
                    "evidence_storage_path": evidence_path,
                    "review_status": "pending",
                },
                use_service_role=True,
            )
        )[0]
        alerts_created.append(inserted)

    # Update session counters only when alerts fire or detected count changed
    new_detected = int(result["faces_count"])
    prev_detected = int(sess.get("students_detected") or 0)
    if alerts_created or new_detected != prev_detected:
        new_alert_count = int(sess.get("alert_count") or 0) + len(alerts_created)
        sess["students_detected"] = new_detected
        sess["alert_count"] = new_alert_count
        _SESSION_CACHE[session_id] = (now_mono, sess)
        try:
            await supabase_client.update(
                "examination_sessions",
                {"id": f"eq.{session_id}"},
                {"students_detected": new_detected, "alert_count": new_alert_count},
                use_service_role=True,
            )
        except Exception as exc:
            logger.debug("Session counter update failed: %s", exc)

    return {
        "backend_ready": bool(result["head_pose_ready"]),
        "backend": result["head_pose_backend"],
        "phone_detector_ready": bool(result["phone_detector_ready"]),
        "phone_detector_backend": result["phone_detector_backend"],
        "faces_count": result["faces_count"],
        "persons_count": result["persons_count"],
        "poses": result["poses"],
        "phones": result["phones"],
        "recent_direction_switches": result["recent_direction_switches"],
        "inference_ms": result["inference_ms"],
        "alerts_created": alerts_created,
    }


@router.get("/alerts")
async def list_exam_alerts(
    exam_session_id: str | None = Query(default=None),
    review_status: str | None = Query(default=None),
    severity: str | None = Query(default=None),
    limit: int = Query(default=100, le=500),
    user: AuthenticatedUser = Depends(require_admin_or_faculty),
) -> list[dict[str, Any]]:
    filters: dict[str, Any] = {}
    if exam_session_id:
        filters["exam_session_id"] = f"eq.{exam_session_id}"
    if review_status:
        filters["review_status"] = f"eq.{review_status}"
    if severity:
        filters["severity"] = f"eq.{severity}"
    try:
        return await supabase_client.select(
            "examination_alerts",
            select="*,students(full_name,roll_number),examination_sessions(classroom,examinations(title))",
            filters=filters,
            order="occurred_at.desc",
            limit=limit,
            use_service_role=True,
        )
    except SupabaseError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc


@router.get("/alerts/{alert_id}/evidence-url")
async def get_alert_evidence_url(
    alert_id: str,
    user: AuthenticatedUser = Depends(require_admin_or_faculty),
) -> dict[str, Any]:
    rows = await supabase_client.select(
        "examination_alerts",
        select="id,evidence_storage_path",
        filters={"id": f"eq.{alert_id}"},
        limit=1,
        use_service_role=True,
    )
    if not rows or not rows[0].get("evidence_storage_path"):
        raise HTTPException(status_code=404, detail="No evidence snapshot attached to this alert")
    url = await supabase_client.create_signed_url("examination-evidence", rows[0]["evidence_storage_path"], expires_in=300)
    return {"signed_url": url, "expires_in_seconds": 300}


@router.patch("/alerts/{alert_id}/review")
async def review_exam_alert(
    alert_id: str,
    body: AlertReviewRequest,
    user: AuthenticatedUser = Depends(require_admin_or_faculty),
) -> dict[str, Any]:
    allowed = {"pending", "reviewed", "dismissed", "flagged_for_followup"}
    if body.review_status not in allowed:
        raise HTTPException(status_code=400, detail=f"review_status must be one of {sorted(allowed)}")
    rows = await supabase_client.update(
        "examination_alerts",
        {"id": f"eq.{alert_id}"},
        {
            "review_status": body.review_status,
            "review_notes": body.review_notes,
            "reviewed_by": user.id,
            "reviewed_at": datetime.now(timezone.utc).isoformat(),
        },
        use_service_role=True,
    )
    if not rows:
        raise HTTPException(status_code=404, detail="Alert not found")
    await asyncio.gather(
        supabase_client.insert(
            "examination_reviews",
            {
                "alert_id": alert_id,
                "exam_session_id": rows[0]["exam_session_id"],
                "reviewer_profile_id": user.id,
                "decision": body.review_status,
                "notes": body.review_notes,
            },
            use_service_role=True,
        ),
        write_audit_log(user, "review_exam_alert", "examination_alerts", alert_id, body.model_dump()),
    )
    return rows[0]
