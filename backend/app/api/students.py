"""Student management, B1/B2 subgroup assignment, CSV import/export, and private biometric registration."""

from __future__ import annotations

import csv
import io
from datetime import datetime, timezone
from typing import Any

import cv2
import numpy as np
from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile
from fastapi.responses import Response
from pydantic import BaseModel, EmailStr

from app.core.audit import write_audit_log
from app.core.auth import AuthenticatedUser, get_current_user, require_admin, require_admin_or_faculty
from app.services.ai_service import ai_service
from app.supabase.client import SupabaseError, supabase_client

router = APIRouter(prefix="/students", tags=["Students & Biometrics"])

ALLOWED_IMAGE_TYPES = {"image/jpeg", "image/png", "image/webp"}
MAX_PHOTO_BYTES = 5 * 1024 * 1024


class StudentCreate(BaseModel):
    full_name: str
    roll_number: str
    enrollment_number: str
    email: EmailStr
    phone: str | None = None
    department_id: str
    class_section_id: str
    subgroup_id: str | None = None
    branch: str = "CS"
    semester: int = 3
    batch: str = "D"
    academic_year: str = "2026-27"
    biometric_consent: bool = False
    non_biometric_alternative: bool = False


class SubgroupBulkAssign(BaseModel):
    student_ids: list[str]
    subgroup_id: str | None


@router.get("")
async def list_students(
    class_section_id: str | None = Query(default=None),
    subgroup_id: str | None = Query(default=None),
    status: str | None = Query(default=None),
    search: str | None = Query(default=None),
    user: AuthenticatedUser = Depends(get_current_user),
) -> list[dict[str, Any]]:
    filters: dict[str, Any] = {}
    if class_section_id:
        filters["class_section_id"] = f"eq.{class_section_id}"
    if subgroup_id:
        filters["subgroup_id"] = "is.null" if subgroup_id == "unassigned" else f"eq.{subgroup_id}"
    if status:
        filters["status"] = f"eq.{status}"

    # Students may only see their own profile, never other students' biometric info
    if user.role == "student":
        if not user.student_id:
            return []
        filters["id"] = f"eq.{user.student_id}"

    try:
        rows = await supabase_client.select(
            "students",
            select="id,profile_id,department_id,class_section_id,subgroup_id,full_name,roll_number,enrollment_number,email,phone,branch,semester,batch,academic_year,photo_storage_path,face_registered,embedding_model,embedding_version,biometric_consent,non_biometric_alternative,status,registration_date,created_at,student_subgroups(id,code,name),departments(code,name),class_sections(display_name,batch,semester,branch)",
            filters=filters,
            order="roll_number.asc",
            user_jwt=user.access_token,
            use_service_role=False,
        )
        if search:
            q = search.strip().lower()
            rows = [
                r for r in rows
                if q in (r.get("full_name") or "").lower()
                or q in (r.get("roll_number") or "").lower()
                or q in (r.get("enrollment_number") or "").lower()
                or q in (r.get("email") or "").lower()
            ]
        return rows
    except SupabaseError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc


@router.post("")
async def create_student(body: StudentCreate, user: AuthenticatedUser = Depends(require_admin)) -> dict[str, Any]:
    payload = body.model_dump()
    payload["roll_number"] = payload["roll_number"].strip().upper()
    payload["enrollment_number"] = payload["enrollment_number"].strip().upper()
    if payload["biometric_consent"]:
        payload["biometric_consent_at"] = datetime.now(timezone.utc).isoformat()
    try:
        row = (await supabase_client.insert("students", payload, use_service_role=True))[0]
        await write_audit_log(user, "create_student", "students", row["id"], {"roll_number": row["roll_number"]})
        try:
            await supabase_client.insert(
                "notifications",
                {
                    "target_role": "admin",
                    "category": "student_registration",
                    "severity": "success",
                    "title": f"Student Registered: {row['full_name']}",
                    "message": f"Roll {row['roll_number']} • Batch {row['batch']} • Sem {row['semester']}",
                    "link": "/students",
                },
                use_service_role=True,
            )
        except Exception:
            pass
        return row
    except SupabaseError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc


@router.patch("/{student_id}")
async def update_student(student_id: str, body: dict[str, Any], user: AuthenticatedUser = Depends(require_admin)) -> dict[str, Any]:
    allowed = {
        "full_name", "roll_number", "enrollment_number", "email", "phone",
        "department_id", "class_section_id", "subgroup_id", "branch", "semester",
        "batch", "academic_year", "biometric_consent", "non_biometric_alternative", "status",
    }
    clean = {k: v for k, v in body.items() if k in allowed}
    if "biometric_consent" in clean and clean["biometric_consent"]:
        clean["biometric_consent_at"] = datetime.now(timezone.utc).isoformat()
    if not clean:
        raise HTTPException(status_code=400, detail="No valid fields provided")
    try:
        rows = await supabase_client.update("students", {"id": f"eq.{student_id}"}, clean, use_service_role=True)
        if not rows:
            raise HTTPException(status_code=404, detail="Student not found")
        await write_audit_log(user, "update_student", "students", student_id, clean)
        return rows[0]
    except SupabaseError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc


@router.post("/subgroups/bulk-assign")
async def bulk_assign_subgroup(body: SubgroupBulkAssign, user: AuthenticatedUser = Depends(require_admin)) -> dict[str, Any]:
    if not body.student_ids:
        raise HTTPException(status_code=400, detail="No students selected")
    updated = 0
    try:
        for sid in body.student_ids:
            rows = await supabase_client.update(
                "students",
                {"id": f"eq.{sid}"},
                {"subgroup_id": body.subgroup_id},
                use_service_role=True,
            )
            updated += len(rows)
        await write_audit_log(user, "bulk_assign_subgroup", "students", None, {"count": updated, "subgroup_id": body.subgroup_id})
        return {"updated": updated, "subgroup_id": body.subgroup_id}
    except SupabaseError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc


@router.post("/{student_id}/photo")
async def register_student_photo_and_embedding(
    student_id: str,
    file: UploadFile = File(...),
    biometric_consent: bool = Form(default=True),
    user: AuthenticatedUser = Depends(require_admin_or_faculty),
) -> dict[str, Any]:
    """Upload student photograph to private bucket, generate & encrypt face embedding."""
    if file.content_type not in ALLOWED_IMAGE_TYPES:
        raise HTTPException(status_code=400, detail=f"Unsupported file type '{file.content_type}'. Use JPEG, PNG, or WebP.")
    data = await file.read()
    if len(data) > MAX_PHOTO_BYTES:
        raise HTTPException(status_code=400, detail="Photo exceeds 5 MB maximum size.")

    arr = np.frombuffer(data, dtype=np.uint8)
    frame = cv2.imdecode(arr, cv2.IMREAD_COLOR)
    if frame is None:
        raise HTTPException(status_code=400, detail="Could not decode uploaded image.")

    ext = "jpg" if "jpeg" in file.content_type else ("png" if "png" in file.content_type else "webp")
    photo_path = f"students/{student_id}/profile.{ext}"

    try:
        await supabase_client.upload_bytes("student-photos", photo_path, data, content_type=file.content_type, upsert=True)
    except SupabaseError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc

    # Face detection & optional encrypted embedding extraction
    # Use relaxed threshold (0.40) + resized retry for reliable single-student enrollment
    detector_available = ai_service.detector.backend_name != "unavailable"
    faces = ai_service.detector.detect(frame, min_confidence=0.45) if detector_available else []
    if detector_available and not faces:
        # Retry with gentle contrast enhancement & 640px downscale (handles large/dim webcams)
        h, w = frame.shape[:2]
        scale = min(1.0, 640.0 / max(w, h))
        resized = cv2.resize(frame, (int(w * scale), int(h * scale))) if scale < 1.0 else frame
        retry_faces = ai_service.detector.detect(resized, min_confidence=0.35)
        if retry_faces:
            # Map bboxes & landmarks back to original image scale
            inv = 1.0 / scale
            for rf in retry_faces:
                rf.bbox = tuple(int(v * inv) for v in rf.bbox)  # type: ignore
                if rf.landmarks is not None:
                    rf.landmarks = rf.landmarks * inv
            faces = retry_faces
    embedding_saved = False
    embedding_model = None
    embedding_dim = None
    embedding_path = None
    warnings: list[str] = []

    if not biometric_consent:
        warnings.append("Biometric consent not granted; photo saved without generating face embedding.")
    elif not detector_available:
        warnings.append(
            "Face detector model is not loaded yet in models/. Restart the backend after running backend/scripts/download_models.py."
        )
    elif not faces:
        warnings.append("No face detected in frame. Move closer to the camera, face forward, and try capturing again.")
    elif not ai_service.recognizer.is_ready:
        warnings.append(
            f"Face recognition model weights not installed in models/ ({ai_service.recognizer.backend_name}); "
            "photo stored privately, embedding pending model setup."
        )
    elif not ai_service.cipher.is_configured:
        warnings.append(
            "BIOMETRIC_ENCRYPTION_KEY is not configured in .env; refusing to store unencrypted biometric embedding."
        )
    else:
        # Use largest detected face
        best_face = max(faces, key=lambda f: f.bbox[2] * f.bbox[3])
        vec = ai_service.recognizer.extract_embedding(frame, best_face)
        if vec is not None:
            encrypted_blob = ai_service.cipher.encrypt_embedding(
                vec,
                model_name=ai_service.recognizer.model_info["model_version"],
                metadata={"student_id": student_id},
            )
            embedding_path = f"embeddings/{student_id}.enc"
            await supabase_client.upload_bytes(
                "face-embeddings",
                embedding_path,
                encrypted_blob,
                content_type="application/octet-stream",
                upsert=True,
            )
            embedding_saved = True
            embedding_model = ai_service.recognizer.model_info["model_version"]
            embedding_dim = int(vec.size)

    update_payload: dict[str, Any] = {
        "photo_storage_path": photo_path,
        "biometric_consent": biometric_consent,
    }
    if biometric_consent:
        update_payload["biometric_consent_at"] = datetime.now(timezone.utc).isoformat()
    if embedding_saved:
        update_payload.update(
            {
                "embedding_storage_path": embedding_path,
                "embedding_model": embedding_model,
                "embedding_dimension": embedding_dim,
                "face_registered": True,
            }
        )

    updated = (await supabase_client.update("students", {"id": f"eq.{student_id}"}, update_payload, use_service_role=True))[0]

    # Keep normalized face_profiles table in sync with students biometric metadata
    try:
        fp_payload: dict[str, Any] = {
            "student_id": student_id,
            "photo_storage_path": photo_path,
            "embedding_storage_path": embedding_path,
            "model_name": embedding_model,
            "model_version": embedding_model,
            "embedding_dimension": embedding_dim,
            "consent_granted": biometric_consent,
            "consent_granted_at": datetime.now(timezone.utc).isoformat() if biometric_consent else None,
            "is_active": True,
            "created_by": user.id,
        }
        await supabase_client.insert(
            "face_profiles",
            fp_payload,
            on_conflict="student_id",
            upsert=True,
            use_service_role=True,
        )
    except Exception:
        pass

    await write_audit_log(
        user,
        "register_student_photo",
        "students",
        student_id,
        {"embedding_saved": embedding_saved, "faces_detected": len(faces)},
    )
    return {
        "student": updated,
        "faces_detected": len(faces),
        "embedding_saved": embedding_saved,
        "embedding_model": embedding_model,
        "warnings": warnings,
    }


@router.get("/{student_id}/photo-url")
async def get_student_signed_photo_url(student_id: str, user: AuthenticatedUser = Depends(get_current_user)) -> dict[str, Any]:
    if user.role == "student" and user.student_id != student_id:
        raise HTTPException(status_code=403, detail="Cannot access another student's private photo")
    rows = await supabase_client.select(
        "students",
        select="id,photo_storage_path",
        filters={"id": f"eq.{student_id}"},
        limit=1,
        use_service_role=True,
    )
    if not rows or not rows[0].get("photo_storage_path"):
        raise HTTPException(status_code=404, detail="Student photo not found")
    url = await supabase_client.create_signed_url("student-photos", rows[0]["photo_storage_path"], expires_in=300)
    return {"signed_url": url, "expires_in_seconds": 300}


@router.get("/export/csv")
async def export_students_csv(user: AuthenticatedUser = Depends(require_admin_or_faculty)) -> Response:
    rows = await supabase_client.select(
        "students",
        select="full_name,roll_number,enrollment_number,email,branch,semester,batch,academic_year,status,face_registered,student_subgroups(code)",
        order="roll_number.asc",
        use_service_role=True,
    )
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(["Full Name", "Roll Number", "Enrollment Number", "Email", "Branch", "Semester", "Batch", "Subgroup", "Academic Year", "Status", "Face Registered"])
    for r in rows:
        sg = r.get("student_subgroups", {}).get("code", "") if isinstance(r.get("student_subgroups"), dict) else ""
        writer.writerow([
            r.get("full_name", ""), r.get("roll_number", ""), r.get("enrollment_number", ""),
            r.get("email", ""), r.get("branch", ""), r.get("semester", ""), r.get("batch", ""),
            sg, r.get("academic_year", ""), r.get("status", ""), r.get("face_registered", False),
        ])
    return Response(
        content=buf.getvalue(),
        media_type="text/csv",
        headers={"Content-Disposition": 'attachment; filename="presentx_students.csv"'},
    )


@router.post("/import/csv")
async def import_students_csv(
    department_id: str = Form(...),
    class_section_id: str = Form(...),
    file: UploadFile = File(...),
    user: AuthenticatedUser = Depends(require_admin),
) -> dict[str, Any]:
    if file.filename and not file.filename.lower().endswith(".csv"):
        raise HTTPException(status_code=400, detail="Only .csv files are accepted.")
    raw_bytes = await file.read()
    if len(raw_bytes) > MAX_PHOTO_BYTES:
        raise HTTPException(status_code=413, detail="CSV file exceeds 5 MB maximum size.")
    try:
        raw = raw_bytes.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise HTTPException(status_code=400, detail="CSV file must be UTF-8 encoded.") from exc
    reader = csv.DictReader(io.StringIO(raw))
    subgroups = await supabase_client.select(
        "student_subgroups",
        filters={"class_section_id": f"eq.{class_section_id}"},
        use_service_role=True,
    )
    sg_map = {sg["code"].upper(): sg["id"] for sg in subgroups}
    created = 0
    errors: list[str] = []

    for idx, row in enumerate(reader, start=2):
        try:
            sg_code = (row.get("Subgroup") or row.get("subgroup") or "").strip().upper()
            payload = {
                "department_id": department_id,
                "class_section_id": class_section_id,
                "subgroup_id": sg_map.get(sg_code) if sg_code else None,
                "full_name": (row.get("Full Name") or row.get("full_name") or "").strip(),
                "roll_number": (row.get("Roll Number") or row.get("roll_number") or "").strip().upper(),
                "enrollment_number": (row.get("Enrollment Number") or row.get("enrollment_number") or "").strip().upper(),
                "email": (row.get("Email") or row.get("email") or "").strip().lower(),
                "branch": (row.get("Branch") or row.get("branch") or "CS").strip(),
                "semester": int(row.get("Semester") or row.get("semester") or 3),
                "batch": (row.get("Batch") or row.get("batch") or "D").strip(),
                "academic_year": (row.get("Academic Year") or row.get("academic_year") or "2026-27").strip(),
            }
            if not payload["full_name"] or not payload["roll_number"] or not payload["email"]:
                errors.append(f"Row {idx}: missing required full_name, roll_number, or email")
                continue
            await supabase_client.insert("students", payload, use_service_role=True)
            created += 1
        except Exception as exc:
            errors.append(f"Row {idx}: {exc}")

    await write_audit_log(user, "import_students_csv", "students", None, {"created": created, "errors": len(errors)})
    return {"created": created, "errors": errors}
