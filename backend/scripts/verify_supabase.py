"""Live verification script for PresentX Supabase integration.

Runs real HTTP checks against the configured Supabase project:
  1. Auth health (GoTrue)
  2. All 33 expected tables presence
  3. RLS rejection of unauthenticated access to protected tables
  4. Official ITM Gwalior seed verification (when service role key is set)
"""

from __future__ import annotations

import asyncio
import sys
from pathlib import Path

import httpx

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.core.config import get_settings

EXPECTED_TABLES = [
    "institutions", "departments", "academic_sessions", "class_sections",
    "subjects", "faculty", "subject_faculty", "students", "student_subgroups",
    "student_enrollments", "profiles", "timetable", "timetable_activities",
    "timetable_versions", "activity_types", "attendance_sessions",
    "attendance_observations", "attendance_observation_matches",
    "attendance_records", "attendance_corrections", "attendance_settings",
    "face_profiles", "face_recognition_logs", "cameras", "camera_configurations",
    "examinations", "examination_sessions", "examination_alerts",
    "examination_reviews", "notifications", "application_settings",
    "audit_logs", "timetable_import_logs",
]


async def main() -> None:
    s = get_settings()
    url = s.supabase_url.rstrip("/")
    pub = s.effective_supabase_public_key
    print(f"Supabase URL: {url}")
    print(f"Publishable key configured: {bool(pub)}")
    print(f"Service-role key configured: {s.supabase_admin_configured}")

    async with httpx.AsyncClient(timeout=10.0) as client:
        # 1. Auth health
        r_auth = await client.get(f"{url}/auth/v1/health", headers={"apikey": pub})
        print(f"[AUTH HEALTH] HTTP {r_auth.status_code}: {r_auth.text[:160]}")

        # 2. Check all 33 tables
        key = s.supabase_service_role_key if s.supabase_admin_configured else pub
        headers = {"apikey": key}
        if s.supabase_admin_configured or key.startswith("eyJ"):
            headers["Authorization"] = f"Bearer {key}"

        existing: list[str] = []
        missing: list[str] = []
        for tbl in EXPECTED_TABLES:
            r = await client.get(f"{url}/rest/v1/{tbl}", params={"select": "id" if tbl != "application_settings" else "key", "limit": "1"}, headers=headers)
            if r.status_code == 404 and "PGRST205" in r.text:
                missing.append(tbl)
            elif r.status_code in (200, 206, 401, 403):
                existing.append(tbl)
            else:
                missing.append(f"{tbl} (HTTP {r.status_code})")

        print(f"[TABLES] Existing: {len(existing)}/{len(EXPECTED_TABLES)} | Missing: {len(missing)}")
        if missing:
            print("  Missing:", ", ".join(missing))

        # 3. Verify unauthenticated RLS protection on students & face_profiles
        if "students" in existing:
            r_stu = await client.get(f"{url}/rest/v1/students", params={"select": "id", "limit": "1"}, headers={"apikey": pub})
            print(f"[RLS CHECK - students anon] HTTP {r_stu.status_code} rows={r_stu.text[:80]}")
        if "face_profiles" in existing:
            r_fp = await client.get(f"{url}/rest/v1/face_profiles", params={"select": "id", "limit": "1"}, headers={"apikey": pub})
            print(f"[RLS CHECK - face_profiles anon] HTTP {r_fp.status_code} rows={r_fp.text[:80]}")

        # 4. Seed verification (requires service role)
        if s.supabase_admin_configured and not missing:
            r_sub = await client.get(f"{url}/rest/v1/subjects", params={"select": "code,name"}, headers=headers)
            r_fac = await client.get(f"{url}/rest/v1/faculty", params={"select": "full_name"}, headers=headers)
            r_act = await client.get(f"{url}/rest/v1/timetable_activities", params={"select": "id"}, headers=headers)
            print(f"[SEED] Subjects={len(r_sub.json())} Faculty={len(r_fac.json())} Activities={len(r_act.json())}")


if __name__ == "__main__":
    asyncio.run(main())
