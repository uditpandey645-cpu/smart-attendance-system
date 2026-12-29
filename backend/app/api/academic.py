"""Academic structure, faculty, subjects, and department management routes."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel

from app.core.audit import write_audit_log
from app.core.auth import AuthenticatedUser, get_current_user, require_admin
from app.supabase.client import SupabaseError, supabase_client

router = APIRouter(prefix="/academic", tags=["Academic Management"])


class DepartmentCreate(BaseModel):
    code: str
    name: str
    institute_name: str = "Institute of Technology & Management, Gwalior"
    hod_name: str | None = None
    description: str | None = None


class FacultyCreate(BaseModel):
    department_id: str
    employee_code: str | None = None
    full_name: str
    designation: str | None = "Faculty"
    email: str | None = None
    phone: str | None = None
    status: str = "active"


class SubjectCreate(BaseModel):
    department_id: str
    academic_session_id: str
    code: str
    name: str
    short_name: str | None = None
    semester: int = 3
    subject_type: str = "theory"
    credits: int | None = None


class SubjectFacultyAssign(BaseModel):
    subject_id: str
    faculty_id: str
    class_section_id: str | None = None
    role: str = "primary"
    is_primary: bool = True


class SubgroupCreate(BaseModel):
    class_section_id: str
    code: str
    name: str
    description: str | None = None


@router.get("/departments")
async def list_departments(user: AuthenticatedUser = Depends(get_current_user)) -> list[dict[str, Any]]:
    try:
        return await supabase_client.select("departments", order="code.asc", user_jwt=user.access_token, use_service_role=False)
    except SupabaseError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc


@router.post("/departments")
async def create_department(body: DepartmentCreate, user: AuthenticatedUser = Depends(require_admin)) -> dict[str, Any]:
    try:
        row = (await supabase_client.insert("departments", body.model_dump(), use_service_role=True))[0]
        await write_audit_log(user, "create_department", "departments", row["id"], body.model_dump())
        return row
    except SupabaseError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc


@router.get("/sessions")
async def list_academic_sessions(user: AuthenticatedUser = Depends(get_current_user)) -> list[dict[str, Any]]:
    try:
        return await supabase_client.select("academic_sessions", order="start_date.desc", user_jwt=user.access_token, use_service_role=False)
    except SupabaseError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc


@router.get("/sections")
async def list_class_sections(user: AuthenticatedUser = Depends(get_current_user)) -> list[dict[str, Any]]:
    try:
        return await supabase_client.select(
            "class_sections",
            select="*,departments(code,name),academic_sessions(name,is_current)",
            order="display_name.asc",
            user_jwt=user.access_token,
            use_service_role=False,
        )
    except SupabaseError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc


@router.get("/subgroups")
async def list_subgroups(
    class_section_id: str | None = Query(default=None),
    user: AuthenticatedUser = Depends(get_current_user),
) -> list[dict[str, Any]]:
    filters = {"class_section_id": f"eq.{class_section_id}"} if class_section_id else None
    try:
        return await supabase_client.select("student_subgroups", filters=filters, order="code.asc", user_jwt=user.access_token, use_service_role=False)
    except SupabaseError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc


@router.post("/subgroups")
async def create_subgroup(body: SubgroupCreate, user: AuthenticatedUser = Depends(require_admin)) -> dict[str, Any]:
    try:
        row = (await supabase_client.insert("student_subgroups", body.model_dump(), use_service_role=True))[0]
        await write_audit_log(user, "create_subgroup", "student_subgroups", row["id"], body.model_dump())
        return row
    except SupabaseError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc


@router.get("/faculty")
async def list_faculty(user: AuthenticatedUser = Depends(get_current_user)) -> list[dict[str, Any]]:
    try:
        return await supabase_client.select(
            "faculty",
            select="*,departments(code,name),subject_faculty(subject_id,role,subjects(code,name))",
            order="full_name.asc",
            user_jwt=user.access_token,
            use_service_role=False,
        )
    except SupabaseError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc


@router.post("/faculty")
async def create_faculty(body: FacultyCreate, user: AuthenticatedUser = Depends(require_admin)) -> dict[str, Any]:
    try:
        row = (await supabase_client.insert("faculty", body.model_dump(), use_service_role=True))[0]
        await write_audit_log(user, "create_faculty", "faculty", row["id"], {"full_name": body.full_name})
        return row
    except SupabaseError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc


@router.patch("/faculty/{faculty_id}")
async def update_faculty(faculty_id: str, body: dict[str, Any], user: AuthenticatedUser = Depends(require_admin)) -> dict[str, Any]:
    allowed = {"department_id", "employee_code", "full_name", "designation", "email", "phone", "status"}
    clean = {k: v for k, v in body.items() if k in allowed}
    if not clean:
        raise HTTPException(status_code=400, detail="No valid fields provided")
    try:
        rows = await supabase_client.update("faculty", {"id": f"eq.{faculty_id}"}, clean, use_service_role=True)
        if not rows:
            raise HTTPException(status_code=404, detail="Faculty not found")
        await write_audit_log(user, "update_faculty", "faculty", faculty_id, clean)
        return rows[0]
    except SupabaseError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc


@router.delete("/faculty/{faculty_id}")
async def deactivate_faculty(faculty_id: str, user: AuthenticatedUser = Depends(require_admin)) -> dict[str, Any]:
    try:
        rows = await supabase_client.update("faculty", {"id": f"eq.{faculty_id}"}, {"status": "inactive"}, use_service_role=True)
        if not rows:
            raise HTTPException(status_code=404, detail="Faculty not found")
        await write_audit_log(user, "deactivate_faculty", "faculty", faculty_id)
        return rows[0]
    except SupabaseError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc


@router.get("/subjects")
async def list_subjects(user: AuthenticatedUser = Depends(get_current_user)) -> list[dict[str, Any]]:
    try:
        return await supabase_client.select(
            "subjects",
            select="*,departments(code,name),subject_faculty(id,faculty_id,role,is_primary,faculty(full_name))",
            order="code.asc",
            user_jwt=user.access_token,
            use_service_role=False,
        )
    except SupabaseError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc


@router.post("/subjects")
async def create_subject(body: SubjectCreate, user: AuthenticatedUser = Depends(require_admin)) -> dict[str, Any]:
    try:
        row = (await supabase_client.insert("subjects", body.model_dump(), use_service_role=True))[0]
        await write_audit_log(user, "create_subject", "subjects", row["id"], {"code": body.code, "name": body.name})
        return row
    except SupabaseError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc


@router.post("/subject-faculty")
async def assign_subject_faculty(body: SubjectFacultyAssign, user: AuthenticatedUser = Depends(require_admin)) -> dict[str, Any]:
    try:
        row = (await supabase_client.insert("subject_faculty", body.model_dump(), use_service_role=True))[0]
        await write_audit_log(user, "assign_subject_faculty", "subject_faculty", row["id"], body.model_dump())
        return row
    except SupabaseError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc
