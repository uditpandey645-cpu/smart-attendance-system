"""Attendance Session & Observation Orchestration Service."""

from __future__ import annotations

import logging
import sys
from datetime import date, datetime
from pathlib import Path
from typing import Any

import cv2
import numpy as np

ROOT_DIR = Path(__file__).resolve().parents[3]
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from ai_engine.attendance.engine import calculate_student_attendance

from app.core.clock import Clock, parse_time_str
from app.core.config import get_settings
from app.services.ai_service import ai_service
from app.services.timetable_engine import build_session_dedup_key
from app.supabase.client import SupabaseError, supabase_client

logger = logging.getLogger(__name__)


async def _load_encrypted_gallery(student_ids: list[str]) -> dict[str, np.ndarray]:
    """Load and decrypt face embeddings for enrolled students strictly server-side."""
    if not student_ids or not ai_service.cipher.is_configured:
        return {}
    id_list = ",".join(student_ids)
    rows = await supabase_client.select(
        "students",
        select="id,embedding_storage_path,face_registered,biometric_consent",
        filters={"id": f"in.({id_list})", "face_registered": "eq.true", "biometric_consent": "eq.true"},
        use_service_role=True,
    )
    gallery: dict[str, np.ndarray] = {}
    for r in rows:
        path = r.get("embedding_storage_path")
        if not path:
            continue
        try:
            blob = await supabase_client.download_bytes("face-embeddings", path)
            vec, _, _ = ai_service.cipher.decrypt_embedding(blob)
            gallery[r["id"]] = vec
        except Exception as exc:
            logger.warning("Failed loading embedding for student %s: %s", r["id"], exc)
    return gallery


async def create_or_get_session_for_activity(
    activity: dict[str, Any],
    *,
    session_date: date,
    class_section_id: str,
    auto_created: bool = False,
    camera_id: str | None = None,
    is_test_mode: bool = False,
    default_room: str = "CR 304",
) -> tuple[dict[str, Any], bool]:
    """Idempotently create an attendance session (returns (session, created_new)).

    Uses deterministic `dedup_key` so continuous 100-min labs/PBL and repeated
    scheduler polls NEVER create duplicate sessions.
    """
    settings = get_settings()
    if activity.get("activity_type") in ("lunch", "niwd") or not activity.get("attendance_enabled", False):
        raise ValueError(f"Attendance is disabled for activity type '{activity.get('activity_type')}'")

    dedup_key = build_session_dedup_key(session_date, class_section_id, activity)
    existing = await supabase_client.select(
        "attendance_sessions",
        filters={"dedup_key": f"eq.{dedup_key}"},
        limit=1,
        use_service_role=True,
    )
    if existing:
        return existing[0], False

    tz = Clock(tz_name=settings.app_timezone).tz
    sched_start = datetime.combine(session_date, parse_time_str(activity["start_time"]), tzinfo=tz)
    sched_end = datetime.combine(session_date, parse_time_str(activity["end_time"]), tzinfo=tz)
    duration_min = max(1, int((sched_end - sched_start).total_seconds() // 60))
    interval_min = int(activity.get("observation_interval_minutes") or settings.default_observation_interval_minutes)
    expected_obs = int(activity.get("expected_observations") or max(1, duration_min // interval_min))

    # Resolve enrolled students matching this section AND subgroup (B1 vs B2 strictly isolated!)
    stu_filters: dict[str, Any] = {
        "class_section_id": f"eq.{class_section_id}",
        "status": "eq.active",
    }
    if activity.get("subgroup_id"):
        stu_filters["subgroup_id"] = f"eq.{activity['subgroup_id']}"

    enrolled = await supabase_client.select(
        "students",
        select="id",
        filters=stu_filters,
        use_service_role=True,
    )

    payload = {
        "session_date": session_date.isoformat(),
        "class_section_id": class_section_id,
        "timetable_id": activity.get("timetable_id"),
        "timetable_activity_id": activity.get("id"),
        "subject_id": activity.get("subject_id"),
        "faculty_id": activity.get("faculty_id"),  # Strictly NULL for unassigned labs
        "subgroup_id": activity.get("subgroup_id"),
        "subgroup_code": activity.get("subgroup_code"),
        "camera_id": camera_id,
        "activity_name": activity["activity_name"],
        "subject_code": activity.get("subject_code"),
        "activity_type": activity["activity_type"] if activity["activity_type"] in ("lecture", "lab", "pbl", "other") else "other",
        "classroom": activity.get("classroom") or default_room,
        "continuous_group_key": activity.get("continuous_group_key"),
        "scheduled_start": sched_start.isoformat(),
        "scheduled_end": sched_end.isoformat(),
        "actual_started_at": datetime.now(tz=tz).isoformat(),
        "status": "active",
        "observation_interval_minutes": interval_min,
        "expected_observations": expected_obs,
        "total_enrolled": len(enrolled),
        "pending_count": len(enrolled),
        "attendance_threshold_percent": settings.default_attendance_threshold_percent,
        "auto_created": auto_created,
        "is_test_mode": is_test_mode,
        "dedup_key": dedup_key,
    }

    created = (await supabase_client.insert("attendance_sessions", payload, use_service_role=True))[0]

    # Seed pending attendance_records for all enrolled students (never pre-mark absent)
    if enrolled:
        records = [
            {
                "session_id": created["id"],
                "student_id": s["id"],
                "successful_observations": 0,
                "failed_observations": 0,
                "valid_observations": 0,
                "attendance_percentage": 0.0,
                "status": "pending",
            }
            for s in enrolled
        ]
        await supabase_client.insert("attendance_records", records, use_service_role=True)

    # Notify faculty/admins via Realtime notifications table
    try:
        sg_label = f" ({created['subgroup_code']})" if created.get("subgroup_code") else ""
        await supabase_client.insert(
            "notifications",
            {
                "target_role": "faculty",
                "category": "attendance_session",
                "severity": "info",
                "title": f"Attendance Session Started: {created['activity_name']}{sg_label}",
                "message": f"Room {created['classroom']} • Expected {expected_obs} observations every {interval_min} min.",
                "link": "/attendance",
                "metadata": {"session_id": created["id"]},
            },
            use_service_role=True,
        )
    except Exception:
        pass

    return created, True


async def recalculate_session_records(session_id: str, finalize: bool = False) -> dict[str, Any]:
    """Recalculate all students' attendance records from observation logs."""
    sessions = await supabase_client.select(
        "attendance_sessions",
        filters={"id": f"eq.{session_id}"},
        limit=1,
        use_service_role=True,
    )
    if not sessions:
        raise SupabaseError("Attendance session not found", status_code=404)
    session = sessions[0]

    observations = await supabase_client.select(
        "attendance_observations",
        select="id,status",
        filters={"session_id": f"eq.{session_id}"},
        use_service_role=True,
    )
    valid_obs_count = sum(1 for o in observations if o["status"] == "valid")
    completed_obs_count = len(observations)

    matches = await supabase_client.select(
        "attendance_observation_matches",
        select="student_id,confidence_score,observation_id",
        filters={"session_id": f"eq.{session_id}"},
        use_service_role=True,
    )
    student_matches: dict[str, list[float]] = {}
    for m in matches:
        student_matches.setdefault(m["student_id"], []).append(float(m["confidence_score"]))

    records = await supabase_client.select(
        "attendance_records",
        filters={"session_id": f"eq.{session_id}"},
        use_service_role=True,
    )

    present_count = 0
    absent_count = 0
    pending_count = 0
    threshold = float(session.get("attendance_threshold_percent") or 75.0)

    for rec in records:
        if rec.get("is_manual_override"):
            st = rec["status"]
            if st in ("present", "manual_present", "excused"):
                present_count += 1
            elif st in ("absent", "manual_absent"):
                absent_count += 1
            else:
                pending_count += 1
            continue

        scores = student_matches.get(rec["student_id"], [])
        summary = calculate_student_attendance(
            student_id=rec["student_id"],
            successful_observations=len(scores),
            valid_observations=valid_obs_count,
            expected_observations=int(session.get("expected_observations") or 10),
            threshold_percent=threshold,
            is_finalized=finalize,
        )
        avg_conf = round(sum(scores) / len(scores), 4) if scores else None

        if summary.status == "present":
            present_count += 1
        elif summary.status == "absent":
            absent_count += 1
        else:
            pending_count += 1

        await supabase_client.update(
            "attendance_records",
            {"id": f"eq.{rec['id']}"},
            {
                "successful_observations": summary.successful_observations,
                "failed_observations": summary.failed_observations,
                "valid_observations": summary.valid_observations,
                "attendance_percentage": summary.attendance_percentage,
                "average_confidence": avg_conf,
                "status": summary.status,
            },
            use_service_role=True,
        )

    update_payload: dict[str, Any] = {
        "completed_observations": completed_obs_count,
        "valid_observations": valid_obs_count,
        "present_count": present_count,
        "absent_count": absent_count,
        "pending_count": pending_count,
        "total_enrolled": len(records),
    }
    if finalize:
        update_payload["status"] = "finalized"
        update_payload["finalized_at"] = datetime.now(tz=Clock().tz).isoformat()
        update_payload["actual_ended_at"] = update_payload["finalized_at"]

    updated = (await supabase_client.update("attendance_sessions", {"id": f"eq.{session_id}"}, update_payload, use_service_role=True))[0]
    return updated


async def record_observation(
    session_id: str,
    *,
    observation_number: int | None = None,
    frame_bytes: bytes | None = None,
    camera_id: str | None = None,
) -> dict[str, Any]:
    """Capture/accept a frame, run multi-face AI recognition, persist observation & update aggregates."""
    settings = get_settings()
    sessions = await supabase_client.select(
        "attendance_sessions",
        filters={"id": f"eq.{session_id}"},
        limit=1,
        use_service_role=True,
    )
    if not sessions:
        raise SupabaseError("Attendance session not found", status_code=404)
    session = sessions[0]
    if session["status"] not in ("active", "scheduled"):
        raise SupabaseError(f"Cannot record observation while session is '{session['status']}'", status_code=409)

    existing_obs = await supabase_client.select(
        "attendance_observations",
        select="observation_number",
        filters={"session_id": f"eq.{session_id}"},
        order="observation_number.desc",
        limit=1,
        use_service_role=True,
    )
    next_num = (existing_obs[0]["observation_number"] + 1) if existing_obs else 1
    obs_num = observation_number if observation_number is not None else next_num

    # Duplicate observation prevention
    dup = await supabase_client.select(
        "attendance_observations",
        select="id",
        filters={"session_id": f"eq.{session_id}", "observation_number": f"eq.{obs_num}"},
        limit=1,
        use_service_role=True,
    )
    if dup:
        raise SupabaseError(f"Observation #{obs_num} already exists for this session", status_code=409)

    is_test_mode = False
    error_msg: str | None = None
    frame: np.ndarray | None = None

    if frame_bytes:
        arr = np.frombuffer(frame_bytes, dtype=np.uint8)
        frame = cv2.imdecode(arr, cv2.IMREAD_COLOR)
        if frame is None:
            error_msg = "Invalid image payload"
    else:
        cid = camera_id or session.get("camera_id")
        dev_idx = None
        stream_url = None
        if cid:
            cam_rows = await supabase_client.select("cameras", filters={"id": f"eq.{cid}"}, limit=1, use_service_role=True)
            if cam_rows:
                dev_idx = cam_rows[0].get("device_index")
                stream_url = cam_rows[0].get("stream_url")
        frame, is_test_mode, error_msg = ai_service.camera_manager.capture_frame(
            camera_id=cid or f"session-{session_id}",
            device_index=dev_idx,
            stream_url=stream_url,
            allow_test_mode=settings.allow_test_mode_when_no_camera,
        )

    if frame is None:
        obs = (
            await supabase_client.insert(
                "attendance_observations",
                {
                    "session_id": session_id,
                    "observation_number": obs_num,
                    "camera_id": camera_id or session.get("camera_id"),
                    "status": "no_camera",
                    "error_message": error_msg or "No frame available",
                    "is_test_mode": is_test_mode,
                },
                use_service_role=True,
            )
        )[0]
        await recalculate_session_records(session_id)
        return obs

    records = await supabase_client.select(
        "attendance_records",
        select="student_id",
        filters={"session_id": f"eq.{session_id}"},
        use_service_role=True,
    )
    enrolled_ids = [r["student_id"] for r in records]
    gallery = await _load_encrypted_gallery(enrolled_ids)

    ai_result = ai_service.process_attendance_frame(
        frame,
        gallery=gallery,
        threshold=settings.face_similarity_threshold,
    )

    obs_status = "valid"
    if ai_result["status"] == "low_quality":
        obs_status = "low_quality"
    elif is_test_mode:
        # Test-mode pattern frames do not penalize students as absent
        obs_status = "no_camera"

    obs = (
        await supabase_client.insert(
            "attendance_observations",
            {
                "session_id": session_id,
                "observation_number": obs_num,
                "camera_id": camera_id or session.get("camera_id"),
                "status": obs_status,
                "faces_detected": ai_result["faces_detected"],
                "faces_recognized": ai_result["faces_recognized"],
                "unknown_faces": ai_result["unknown_faces"],
                "average_confidence": ai_result.get("average_confidence"),
                "image_quality_score": ai_result["quality"]["quality_score"],
                "blur_variance": ai_result["quality"]["blur_variance"],
                "is_test_mode": is_test_mode,
                "raw_results": {
                    "detector": ai_result["detector_backend"],
                    "recognizer": ai_result["recognizer_backend"],
                    "recognizer_ready": ai_result["recognizer_ready"],
                    "quality_issues": ai_result["quality"]["issues"],
                },
                "error_message": error_msg,
            },
            use_service_role=True,
        )
    )[0]

    # Insert unique student matches (never assigns unknown faces)
    match_rows = [
        {
            "observation_id": obs["id"],
            "session_id": session_id,
            "student_id": m["student_id"],
            "similarity_score": m["similarity"],
            "confidence_score": m["confidence"],
            "bbox": {"x": m["bbox"][0], "y": m["bbox"][1], "w": m["bbox"][2], "h": m["bbox"][3]},
        }
        for m in ai_result["matches"]
        if m.get("is_known") and m.get("student_id")
    ]
    if match_rows:
        await supabase_client.insert("attendance_observation_matches", match_rows, use_service_role=True)

    await recalculate_session_records(session_id)
    return obs
