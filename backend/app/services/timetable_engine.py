"""Automatic Timetable Detection & Validation Engine.

Uses Asia/Kolkata consistently and supports a mockable Clock for deterministic
testing. Strictly enforces:
  - Continuous 100-minute laboratory & PBL sessions (single session key)
  - B1 / B2 parallel subgroup separation (never assigns both to one student)
  - Missing subgroup -> 'SUBGROUP NOT ASSIGNED' (never guesses)
  - Lunch break (14:20-14:50) -> never generates attendance
  - Saturday -> 'NIWD – NO INSTRUCTIONAL WORKING DAY', never generates attendance
  - Room overrides (Mon P3-P4 NRB 108; Thu P1-P4 NRB 106; default CR 304)
  - Lab faculty remains None until explicitly assigned by an administrator
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta
from typing import Any

from app.core.clock import Clock, format_time_12h, parse_time_str

DAY_NAMES = {
    1: "Monday",
    2: "Tuesday",
    3: "Wednesday",
    4: "Thursday",
    5: "Friday",
    6: "Saturday",
    7: "Sunday",
}


def build_official_itm_seed_activities() -> list[dict[str, Any]]:
    """Canonical in-memory representation matching supabase/seed.sql exactly.

    Used strictly by unit tests and timetable validation utilities when Supabase
    is not yet connected. Production runtime reads activities from Supabase PostgreSQL.
    """
    return [
        # MONDAY (1)
        {"id": "mon-p12-b1", "day_of_week": 1, "period_start": 1, "period_end": 2, "start_time": "11:00:00", "end_time": "12:40:00",
         "activity_type": "lab", "activity_name": "DSA LAB", "subject_code": "CS 303", "subject_name": "DS", "faculty_name": None,
         "subgroup_code": "B1", "classroom": "CR 304", "continuous_group_key": "MON_1100_1240_LAB", "is_continuous": True,
         "duration_minutes": 100, "attendance_enabled": True, "observation_interval_minutes": 5, "expected_observations": 20},
        {"id": "mon-p12-b2", "day_of_week": 1, "period_start": 1, "period_end": 2, "start_time": "11:00:00", "end_time": "12:40:00",
         "activity_type": "lab", "activity_name": "EC Shannon Block", "subject_code": "CS 304", "subject_name": "DCS", "faculty_name": None,
         "subgroup_code": "B2", "classroom": "CR 304", "continuous_group_key": "MON_1100_1240_LAB", "is_continuous": True,
         "duration_minutes": 100, "attendance_enabled": True, "observation_interval_minutes": 5, "expected_observations": 20},
        {"id": "mon-p3", "day_of_week": 1, "period_start": 3, "period_end": 3, "start_time": "12:40:00", "end_time": "13:30:00",
         "activity_type": "lecture", "activity_name": "MATHS", "subject_code": "CS 302", "subject_name": "MATHS", "faculty_name": "Mr. P. S. Tomar",
         "subgroup_code": None, "classroom": "NRB 108", "continuous_group_key": None, "is_continuous": False,
         "duration_minutes": 50, "attendance_enabled": True, "observation_interval_minutes": 5, "expected_observations": 10},
        {"id": "mon-p4", "day_of_week": 1, "period_start": 4, "period_end": 4, "start_time": "13:30:00", "end_time": "14:20:00",
         "activity_type": "lecture", "activity_name": "DS", "subject_code": "CS 303", "subject_name": "DS", "faculty_name": "Dr. Rishi Soni",
         "subgroup_code": None, "classroom": "NRB 108", "continuous_group_key": None, "is_continuous": False,
         "duration_minutes": 50, "attendance_enabled": True, "observation_interval_minutes": 5, "expected_observations": 10},
        {"id": "mon-lunch", "day_of_week": 1, "period_start": 0, "period_end": 0, "start_time": "14:20:00", "end_time": "14:50:00",
         "activity_type": "lunch", "activity_name": "LUNCH BREAK", "subject_code": None, "subject_name": None, "faculty_name": None,
         "subgroup_code": None, "classroom": None, "continuous_group_key": None, "is_continuous": False,
         "duration_minutes": 30, "attendance_enabled": False, "observation_interval_minutes": 5, "expected_observations": 0},
        {"id": "mon-p5", "day_of_week": 1, "period_start": 5, "period_end": 5, "start_time": "14:50:00", "end_time": "15:40:00",
         "activity_type": "lecture", "activity_name": "DCS", "subject_code": "CS 304", "subject_name": "DCS", "faculty_name": "Ms. Sapna Rajput",
         "subgroup_code": None, "classroom": "CR 304", "continuous_group_key": None, "is_continuous": False,
         "duration_minutes": 50, "attendance_enabled": True, "observation_interval_minutes": 5, "expected_observations": 10},
        {"id": "mon-p6", "day_of_week": 1, "period_start": 6, "period_end": 6, "start_time": "15:40:00", "end_time": "16:30:00",
         "activity_type": "lecture", "activity_name": "EEES", "subject_code": "ES 301", "subject_name": "EEES", "faculty_name": "Dr. Prabha Dixit",
         "subgroup_code": None, "classroom": "CR 304", "continuous_group_key": None, "is_continuous": False,
         "duration_minutes": 50, "attendance_enabled": True, "observation_interval_minutes": 5, "expected_observations": 10},
        {"id": "mon-p7", "day_of_week": 1, "period_start": 7, "period_end": 7, "start_time": "16:30:00", "end_time": "17:20:00",
         "activity_type": "lecture", "activity_name": "OOPM", "subject_code": "CS 305", "subject_name": "OOPM", "faculty_name": "Dr. Priusha Narwariya",
         "subgroup_code": None, "classroom": "CR 304", "continuous_group_key": None, "is_continuous": False,
         "duration_minutes": 50, "attendance_enabled": True, "observation_interval_minutes": 5, "expected_observations": 10},

        # TUESDAY (2)
        {"id": "tue-p1", "day_of_week": 2, "period_start": 1, "period_end": 1, "start_time": "11:00:00", "end_time": "11:50:00",
         "activity_type": "lecture", "activity_name": "EEES", "subject_code": "ES 301", "subject_name": "EEES", "faculty_name": "Dr. Prabha Dixit",
         "subgroup_code": None, "classroom": "CR 304", "continuous_group_key": None, "is_continuous": False,
         "duration_minutes": 50, "attendance_enabled": True, "observation_interval_minutes": 5, "expected_observations": 10},
        {"id": "tue-p2", "day_of_week": 2, "period_start": 2, "period_end": 2, "start_time": "11:50:00", "end_time": "12:40:00",
         "activity_type": "lecture", "activity_name": "MATHS", "subject_code": "CS 302", "subject_name": "MATHS", "faculty_name": "Mr. P. S. Tomar",
         "subgroup_code": None, "classroom": "CR 304", "continuous_group_key": None, "is_continuous": False,
         "duration_minutes": 50, "attendance_enabled": True, "observation_interval_minutes": 5, "expected_observations": 10},
        {"id": "tue-p3", "day_of_week": 2, "period_start": 3, "period_end": 3, "start_time": "12:40:00", "end_time": "13:30:00",
         "activity_type": "lecture", "activity_name": "DS", "subject_code": "CS 303", "subject_name": "DS", "faculty_name": "Dr. Rishi Soni",
         "subgroup_code": None, "classroom": "CR 304", "continuous_group_key": None, "is_continuous": False,
         "duration_minutes": 50, "attendance_enabled": True, "observation_interval_minutes": 5, "expected_observations": 10},
        {"id": "tue-p4", "day_of_week": 2, "period_start": 4, "period_end": 4, "start_time": "13:30:00", "end_time": "14:20:00",
         "activity_type": "lecture", "activity_name": "DCS", "subject_code": "CS 304", "subject_name": "DCS", "faculty_name": "Ms. Sapna Rajput",
         "subgroup_code": None, "classroom": "CR 304", "continuous_group_key": None, "is_continuous": False,
         "duration_minutes": 50, "attendance_enabled": True, "observation_interval_minutes": 5, "expected_observations": 10},
        {"id": "tue-lunch", "day_of_week": 2, "period_start": 0, "period_end": 0, "start_time": "14:20:00", "end_time": "14:50:00",
         "activity_type": "lunch", "activity_name": "LUNCH BREAK", "subject_code": None, "subject_name": None, "faculty_name": None,
         "subgroup_code": None, "classroom": None, "continuous_group_key": None, "is_continuous": False,
         "duration_minutes": 30, "attendance_enabled": False, "observation_interval_minutes": 5, "expected_observations": 0},
        {"id": "tue-p56-b1", "day_of_week": 2, "period_start": 5, "period_end": 6, "start_time": "14:50:00", "end_time": "16:30:00",
         "activity_type": "lab", "activity_name": "EC Shannon Block", "subject_code": "CS 304", "subject_name": "DCS", "faculty_name": None,
         "subgroup_code": "B1", "classroom": "CR 304", "continuous_group_key": "TUE_1450_1630_LAB", "is_continuous": True,
         "duration_minutes": 100, "attendance_enabled": True, "observation_interval_minutes": 5, "expected_observations": 20},
        {"id": "tue-p56-b2", "day_of_week": 2, "period_start": 5, "period_end": 6, "start_time": "14:50:00", "end_time": "16:30:00",
         "activity_type": "lab", "activity_name": "Network Lab", "subject_code": "CS 305", "subject_name": "OOPM", "faculty_name": None,
         "subgroup_code": "B2", "classroom": "CR 304", "continuous_group_key": "TUE_1450_1630_LAB", "is_continuous": True,
         "duration_minutes": 100, "attendance_enabled": True, "observation_interval_minutes": 5, "expected_observations": 20},
        {"id": "tue-p7", "day_of_week": 2, "period_start": 7, "period_end": 7, "start_time": "16:30:00", "end_time": "17:20:00",
         "activity_type": "lecture", "activity_name": "OOPM", "subject_code": "CS 305", "subject_name": "OOPM", "faculty_name": "Dr. Priusha Narwariya",
         "subgroup_code": None, "classroom": "CR 304", "continuous_group_key": None, "is_continuous": False,
         "duration_minutes": 50, "attendance_enabled": True, "observation_interval_minutes": 5, "expected_observations": 10},

        # WEDNESDAY (3)
        {"id": "wed-p1", "day_of_week": 3, "period_start": 1, "period_end": 1, "start_time": "11:00:00", "end_time": "11:50:00",
         "activity_type": "lecture", "activity_name": "MATHS", "subject_code": "CS 302", "subject_name": "MATHS", "faculty_name": "Mr. P. S. Tomar",
         "subgroup_code": None, "classroom": "CR 304", "continuous_group_key": None, "is_continuous": False,
         "duration_minutes": 50, "attendance_enabled": True, "observation_interval_minutes": 5, "expected_observations": 10},
        {"id": "wed-p2", "day_of_week": 3, "period_start": 2, "period_end": 2, "start_time": "11:50:00", "end_time": "12:40:00",
         "activity_type": "lecture", "activity_name": "OOPM", "subject_code": "CS 305", "subject_name": "OOPM", "faculty_name": "Dr. Priusha Narwariya",
         "subgroup_code": None, "classroom": "CR 304", "continuous_group_key": None, "is_continuous": False,
         "duration_minutes": 50, "attendance_enabled": True, "observation_interval_minutes": 5, "expected_observations": 10},
        {"id": "wed-p3", "day_of_week": 3, "period_start": 3, "period_end": 3, "start_time": "12:40:00", "end_time": "13:30:00",
         "activity_type": "lecture", "activity_name": "DS", "subject_code": "CS 303", "subject_name": "DS", "faculty_name": "Dr. Rishi Soni",
         "subgroup_code": None, "classroom": "CR 304", "continuous_group_key": None, "is_continuous": False,
         "duration_minutes": 50, "attendance_enabled": True, "observation_interval_minutes": 5, "expected_observations": 10},
        {"id": "wed-p4", "day_of_week": 3, "period_start": 4, "period_end": 4, "start_time": "13:30:00", "end_time": "14:20:00",
         "activity_type": "lecture", "activity_name": "DCS", "subject_code": "CS 304", "subject_name": "DCS", "faculty_name": "Ms. Sapna Rajput",
         "subgroup_code": None, "classroom": "CR 304", "continuous_group_key": None, "is_continuous": False,
         "duration_minutes": 50, "attendance_enabled": True, "observation_interval_minutes": 5, "expected_observations": 10},
        {"id": "wed-lunch", "day_of_week": 3, "period_start": 0, "period_end": 0, "start_time": "14:20:00", "end_time": "14:50:00",
         "activity_type": "lunch", "activity_name": "LUNCH BREAK", "subject_code": None, "subject_name": None, "faculty_name": None,
         "subgroup_code": None, "classroom": None, "continuous_group_key": None, "is_continuous": False,
         "duration_minutes": 30, "attendance_enabled": False, "observation_interval_minutes": 5, "expected_observations": 0},
        {"id": "wed-p5", "day_of_week": 3, "period_start": 5, "period_end": 5, "start_time": "14:50:00", "end_time": "15:40:00",
         "activity_type": "lecture", "activity_name": "EEES", "subject_code": "ES 301", "subject_name": "EEES", "faculty_name": "Dr. Prabha Dixit",
         "subgroup_code": None, "classroom": "CR 304", "continuous_group_key": None, "is_continuous": False,
         "duration_minutes": 50, "attendance_enabled": True, "observation_interval_minutes": 5, "expected_observations": 10},
        {"id": "wed-p67-b1", "day_of_week": 3, "period_start": 6, "period_end": 7, "start_time": "15:40:00", "end_time": "17:20:00",
         "activity_type": "lab", "activity_name": "Python Lab", "subject_code": "CS 306", "subject_name": "JAVA", "faculty_name": None,
         "subgroup_code": "B1", "classroom": "CR 304", "continuous_group_key": "WED_1540_1720_LAB", "is_continuous": True,
         "duration_minutes": 100, "attendance_enabled": True, "observation_interval_minutes": 5, "expected_observations": 20},
        {"id": "wed-p67-b2", "day_of_week": 3, "period_start": 6, "period_end": 7, "start_time": "15:40:00", "end_time": "17:20:00",
         "activity_type": "lab", "activity_name": "DSA LAB", "subject_code": "CS 303", "subject_name": "DS", "faculty_name": None,
         "subgroup_code": "B2", "classroom": "CR 304", "continuous_group_key": "WED_1540_1720_LAB", "is_continuous": True,
         "duration_minutes": 100, "attendance_enabled": True, "observation_interval_minutes": 5, "expected_observations": 20},

        # THURSDAY (4)
        {"id": "thu-p1", "day_of_week": 4, "period_start": 1, "period_end": 1, "start_time": "11:00:00", "end_time": "11:50:00",
         "activity_type": "lecture", "activity_name": "DCS", "subject_code": "CS 304", "subject_name": "DCS", "faculty_name": "Ms. Sapna Rajput",
         "subgroup_code": None, "classroom": "NRB 106", "continuous_group_key": None, "is_continuous": False,
         "duration_minutes": 50, "attendance_enabled": True, "observation_interval_minutes": 5, "expected_observations": 10},
        {"id": "thu-p2", "day_of_week": 4, "period_start": 2, "period_end": 2, "start_time": "11:50:00", "end_time": "12:40:00",
         "activity_type": "lecture", "activity_name": "DS", "subject_code": "CS 303", "subject_name": "DS", "faculty_name": "Dr. Rishi Soni",
         "subgroup_code": None, "classroom": "NRB 106", "continuous_group_key": None, "is_continuous": False,
         "duration_minutes": 50, "attendance_enabled": True, "observation_interval_minutes": 5, "expected_observations": 10},
        {"id": "thu-p3", "day_of_week": 4, "period_start": 3, "period_end": 3, "start_time": "12:40:00", "end_time": "13:30:00",
         "activity_type": "lecture", "activity_name": "MATHS", "subject_code": "CS 302", "subject_name": "MATHS", "faculty_name": "Mr. P. S. Tomar",
         "subgroup_code": None, "classroom": "NRB 106", "continuous_group_key": None, "is_continuous": False,
         "duration_minutes": 50, "attendance_enabled": True, "observation_interval_minutes": 5, "expected_observations": 10},
        {"id": "thu-p4", "day_of_week": 4, "period_start": 4, "period_end": 4, "start_time": "13:30:00", "end_time": "14:20:00",
         "activity_type": "lecture", "activity_name": "EEES", "subject_code": "ES 301", "subject_name": "EEES", "faculty_name": "Dr. Prabha Dixit",
         "subgroup_code": None, "classroom": "NRB 106", "continuous_group_key": None, "is_continuous": False,
         "duration_minutes": 50, "attendance_enabled": True, "observation_interval_minutes": 5, "expected_observations": 10},
        {"id": "thu-lunch", "day_of_week": 4, "period_start": 0, "period_end": 0, "start_time": "14:20:00", "end_time": "14:50:00",
         "activity_type": "lunch", "activity_name": "LUNCH BREAK", "subject_code": None, "subject_name": None, "faculty_name": None,
         "subgroup_code": None, "classroom": None, "continuous_group_key": None, "is_continuous": False,
         "duration_minutes": 30, "attendance_enabled": False, "observation_interval_minutes": 5, "expected_observations": 0},
        {"id": "thu-p56-b1", "day_of_week": 4, "period_start": 5, "period_end": 6, "start_time": "14:50:00", "end_time": "16:30:00",
         "activity_type": "lab", "activity_name": "Network Lab", "subject_code": "CS 305", "subject_name": "OOPM", "faculty_name": None,
         "subgroup_code": "B1", "classroom": "CR 304", "continuous_group_key": "THU_1450_1630_LAB", "is_continuous": True,
         "duration_minutes": 100, "attendance_enabled": True, "observation_interval_minutes": 5, "expected_observations": 20},
        {"id": "thu-p56-b2", "day_of_week": 4, "period_start": 5, "period_end": 6, "start_time": "14:50:00", "end_time": "16:30:00",
         "activity_type": "lab", "activity_name": "Python Lab", "subject_code": "CS 306", "subject_name": "JAVA", "faculty_name": None,
         "subgroup_code": "B2", "classroom": "CR 304", "continuous_group_key": "THU_1450_1630_LAB", "is_continuous": True,
         "duration_minutes": 100, "attendance_enabled": True, "observation_interval_minutes": 5, "expected_observations": 20},
        {"id": "thu-p7", "day_of_week": 4, "period_start": 7, "period_end": 7, "start_time": "16:30:00", "end_time": "17:20:00",
         "activity_type": "lecture", "activity_name": "OOPM", "subject_code": "CS 305", "subject_name": "OOPM", "faculty_name": "Dr. Priusha Narwariya",
         "subgroup_code": None, "classroom": "CR 304", "continuous_group_key": None, "is_continuous": False,
         "duration_minutes": 50, "attendance_enabled": True, "observation_interval_minutes": 5, "expected_observations": 10},

        # FRIDAY (5)
        {"id": "fri-p1", "day_of_week": 5, "period_start": 1, "period_end": 1, "start_time": "11:00:00", "end_time": "11:50:00",
         "activity_type": "lecture", "activity_name": "OOPM", "subject_code": "CS 305", "subject_name": "OOPM", "faculty_name": "Dr. Priusha Narwariya",
         "subgroup_code": None, "classroom": "CR 304", "continuous_group_key": None, "is_continuous": False,
         "duration_minutes": 50, "attendance_enabled": True, "observation_interval_minutes": 5, "expected_observations": 10},
        {"id": "fri-p2", "day_of_week": 5, "period_start": 2, "period_end": 2, "start_time": "11:50:00", "end_time": "12:40:00",
         "activity_type": "lecture", "activity_name": "DCS", "subject_code": "CS 304", "subject_name": "DCS", "faculty_name": "Ms. Sapna Rajput",
         "subgroup_code": None, "classroom": "CR 304", "continuous_group_key": None, "is_continuous": False,
         "duration_minutes": 50, "attendance_enabled": True, "observation_interval_minutes": 5, "expected_observations": 10},
        {"id": "fri-p3", "day_of_week": 5, "period_start": 3, "period_end": 3, "start_time": "12:40:00", "end_time": "13:30:00",
         "activity_type": "lecture", "activity_name": "DS", "subject_code": "CS 303", "subject_name": "DS", "faculty_name": "Dr. Rishi Soni",
         "subgroup_code": None, "classroom": "CR 304", "continuous_group_key": None, "is_continuous": False,
         "duration_minutes": 50, "attendance_enabled": True, "observation_interval_minutes": 5, "expected_observations": 10},
        {"id": "fri-p4", "day_of_week": 5, "period_start": 4, "period_end": 4, "start_time": "13:30:00", "end_time": "14:20:00",
         "activity_type": "lecture", "activity_name": "MATHS", "subject_code": "CS 302", "subject_name": "MATHS", "faculty_name": "Mr. P. S. Tomar",
         "subgroup_code": None, "classroom": "CR 304", "continuous_group_key": None, "is_continuous": False,
         "duration_minutes": 50, "attendance_enabled": True, "observation_interval_minutes": 5, "expected_observations": 10},
        {"id": "fri-lunch", "day_of_week": 5, "period_start": 0, "period_end": 0, "start_time": "14:20:00", "end_time": "14:50:00",
         "activity_type": "lunch", "activity_name": "LUNCH BREAK", "subject_code": None, "subject_name": None, "faculty_name": None,
         "subgroup_code": None, "classroom": None, "continuous_group_key": None, "is_continuous": False,
         "duration_minutes": 30, "attendance_enabled": False, "observation_interval_minutes": 5, "expected_observations": 0},
        {"id": "fri-p5", "day_of_week": 5, "period_start": 5, "period_end": 5, "start_time": "14:50:00", "end_time": "15:40:00",
         "activity_type": "lecture", "activity_name": "EEES", "subject_code": "ES 301", "subject_name": "EEES", "faculty_name": "Dr. Prabha Dixit",
         "subgroup_code": None, "classroom": "CR 304", "continuous_group_key": None, "is_continuous": False,
         "duration_minutes": 50, "attendance_enabled": True, "observation_interval_minutes": 5, "expected_observations": 10},
        {"id": "fri-p67-pbl", "day_of_week": 5, "period_start": 6, "period_end": 7, "start_time": "15:40:00", "end_time": "17:20:00",
         "activity_type": "pbl", "activity_name": "PBL", "subject_code": "PBL", "subject_name": "Project-Based Learning", "faculty_name": "Ms. Smriti Bhadoriya",
         "subgroup_code": None, "classroom": "CR 304", "continuous_group_key": "FRI_1540_1720_PBL", "is_continuous": True,
         "duration_minutes": 100, "attendance_enabled": True, "observation_interval_minutes": 5, "expected_observations": 20},

        # SATURDAY (6): NIWD
        {"id": "sat-niwd", "day_of_week": 6, "period_start": 0, "period_end": 0, "start_time": "00:00:00", "end_time": "23:59:59",
         "activity_type": "niwd", "activity_name": "NIWD – No Instructional Working Day", "subject_code": None, "subject_name": None,
         "faculty_name": None, "subgroup_code": None, "classroom": None, "continuous_group_key": None, "is_continuous": False,
         "duration_minutes": 1439, "attendance_enabled": False, "observation_interval_minutes": 5, "expected_observations": 0},
    ]


def build_session_dedup_key(session_date: date, class_section_id: str, activity: dict[str, Any]) -> str:
    """Create a deterministic unique session key preventing duplicate sessions.

    Continuous 100-min labs/PBL share their `continuous_group_key` per subgroup so
    Period 1+2 (or Period 5+6, or Period 6+7) NEVER produce two sessions!
    """
    sg = (activity.get("subgroup_code") or "ALL").upper()
    group_key = activity.get("continuous_group_key")
    if group_key:
        return f"{session_date.isoformat()}:{class_section_id}:{group_key}:{sg}"
    act_id = activity.get("id") or f"{activity.get('day_of_week')}-{activity.get('start_time')}"
    return f"{session_date.isoformat()}:{class_section_id}:{act_id}:{sg}"


def resolve_period_label(activity: dict[str, Any], current_t: time) -> str:
    p_start = int(activity.get("period_start") or 0)
    p_end = int(activity.get("period_end") or p_start)
    if p_start == 0:
        return activity.get("activity_type", "").upper()
    if p_start == p_end:
        return f"Period {p_start}"
    # Determine which sub-period inside a continuous block corresponds to current_t
    start_dt = datetime.combine(date.today(), parse_time_str(activity["start_time"]))
    cur_dt = datetime.combine(date.today(), current_t)
    elapsed_min = max(0.0, (cur_dt - start_dt).total_seconds() / 60.0)
    offset_period = int(elapsed_min // 50)
    active_p = min(p_end, p_start + offset_period)
    return f"Period {active_p} (Continuous P{p_start}–P{p_end})"


@dataclass
class ActiveLectureResolution:
    status: str  # in_progress | lunch_break | niwd | no_active_lecture | subgroup_not_assigned
    label: str
    current_date: str
    current_day: str
    day_of_week: int
    current_time: str
    current_time_12h: str
    timezone: str
    attendance_enabled: bool
    active_activities: list[dict[str, Any]] = field(default_factory=list)
    next_activity: dict[str, Any] | None = None
    remaining_minutes: int = 0
    default_room: str = "CR 304"

    def to_dict(self) -> dict[str, Any]:
        return {
            "status": self.status,
            "label": self.label,
            "current_date": self.current_date,
            "current_day": self.current_day,
            "day_of_week": self.day_of_week,
            "current_time": self.current_time,
            "current_time_12h": self.current_time_12h,
            "timezone": self.timezone,
            "attendance_enabled": self.attendance_enabled,
            "remaining_minutes": self.remaining_minutes,
            "default_room": self.default_room,
            "active_activities": self.active_activities,
            "next_activity": self.next_activity,
        }


def _enrich_activity(act: dict[str, Any], default_room: str, current_t: time, session_date: date) -> dict[str, Any]:
    s_time = parse_time_str(act["start_time"])
    e_time = parse_time_str(act["end_time"])
    now_dt = datetime.combine(session_date, current_t)
    end_dt = datetime.combine(session_date, e_time)
    start_dt = datetime.combine(session_date, s_time)
    rem_min = max(0, int((end_dt - now_dt).total_seconds() // 60)) if end_dt > now_dt else 0

    fac_obj = act.get("faculty")
    faculty_name = act.get("faculty_name")
    if faculty_name is None and isinstance(fac_obj, dict):
        faculty_name = fac_obj.get("full_name")

    sub_obj = act.get("subjects")
    subject_name = act.get("subject_name")
    if subject_name is None and isinstance(sub_obj, dict):
        subject_name = sub_obj.get("name")

    classroom = act.get("classroom") or default_room
    duration = int(act.get("duration_minutes") or ((end_dt - start_dt).total_seconds() // 60))
    interval = int(act.get("observation_interval_minutes") or 5)
    expected_obs = int(act.get("expected_observations") or (duration // interval if act.get("attendance_enabled") else 0))

    return {
        **act,
        "faculty_name": faculty_name,
        "subject_name": subject_name,
        "classroom": classroom,
        "period_label": resolve_period_label(act, current_t),
        "start_time_12h": format_time_12h(s_time),
        "end_time_12h": format_time_12h(e_time),
        "duration_minutes": duration,
        "expected_observations": expected_obs,
        "remaining_minutes": rem_min,
        "dedup_key": build_session_dedup_key(session_date, str(act.get("class_section_id") or "default"), act),
    }


def resolve_active_lecture(
    activities: list[dict[str, Any]],
    *,
    now: datetime | None = None,
    clock: Clock | None = None,
    subgroup_code: str | None = None,
    require_subgroup_for_parallel: bool = False,
    default_room: str = "CR 304",
    tz_name: str = "Asia/Kolkata",
) -> ActiveLectureResolution:
    """Resolve what is currently active for a class section at `now`."""
    clk = clock or Clock(tz_name=tz_name)
    dt = (now.astimezone(clk.tz) if now and now.tzinfo else now.replace(tzinfo=clk.tz)) if now else clk.now()
    dow = dt.isoweekday()  # 1=Mon ... 6=Sat, 7=Sun
    cur_t = dt.time().replace(microsecond=0)
    today = dt.date()

    base = {
        "current_date": today.isoformat(),
        "current_day": DAY_NAMES.get(dow, "Unknown"),
        "day_of_week": dow,
        "current_time": cur_t.strftime("%H:%M:%S"),
        "current_time_12h": format_time_12h(cur_t),
        "timezone": tz_name,
        "default_room": default_room,
    }

    # Saturday is strictly NIWD
    if dow == 6:
        return ActiveLectureResolution(
            status="niwd",
            label="NIWD – NO INSTRUCTIONAL WORKING DAY",
            attendance_enabled=False,
            active_activities=[],
            next_activity=None,
            remaining_minutes=0,
            **base,
        )

    day_acts = [a for a in activities if int(a.get("day_of_week", 0)) == dow and a.get("is_active", True)]
    day_acts.sort(key=lambda a: parse_time_str(a["start_time"]))

    # Find matching current slots [start_time, end_time)
    matching = [
        a for a in day_acts
        if parse_time_str(a["start_time"]) <= cur_t < parse_time_str(a["end_time"])
    ]

    # Find next upcoming instructional activity today
    upcoming = [
        a for a in day_acts
        if parse_time_str(a["start_time"]) > cur_t
        and a.get("activity_type") not in ("lunch", "niwd")
        and (not subgroup_code or not a.get("subgroup_code") or a.get("subgroup_code", "").upper() == subgroup_code.upper())
    ]
    next_act = _enrich_activity(upcoming[0], default_room, cur_t, today) if upcoming else None

    if not matching:
        return ActiveLectureResolution(
            status="no_active_lecture",
            label="NO ACTIVE LECTURE",
            attendance_enabled=False,
            active_activities=[],
            next_activity=next_act,
            remaining_minutes=0,
            **base,
        )

    # Check lunch / niwd
    first_type = matching[0].get("activity_type")
    if first_type == "niwd":
        return ActiveLectureResolution(
            status="niwd",
            label="NIWD – NO INSTRUCTIONAL WORKING DAY",
            attendance_enabled=False,
            active_activities=[],
            next_activity=None,
            remaining_minutes=0,
            **base,
        )
    if first_type == "lunch":
        enriched_lunch = _enrich_activity(matching[0], default_room, cur_t, today)
        return ActiveLectureResolution(
            status="lunch_break",
            label="LUNCH BREAK",
            attendance_enabled=False,
            active_activities=[enriched_lunch],
            next_activity=next_act,
            remaining_minutes=enriched_lunch["remaining_minutes"],
            **base,
        )

    # Parallel subgroup resolution (B1 / B2)
    is_parallel = any(a.get("subgroup_code") for a in matching)
    if is_parallel and subgroup_code:
        sg = subgroup_code.upper().strip()
        filtered = [a for a in matching if (a.get("subgroup_code") or "").upper() == sg]
        if not filtered:
            return ActiveLectureResolution(
                status="no_active_lecture",
                label="NO ACTIVE LECTURE",
                attendance_enabled=False,
                active_activities=[],
                next_activity=next_act,
                remaining_minutes=0,
                **base,
            )
        enriched = [_enrich_activity(a, default_room, cur_t, today) for a in filtered]
    elif is_parallel and require_subgroup_for_parallel and not subgroup_code:
        return ActiveLectureResolution(
            status="subgroup_not_assigned",
            label="SUBGROUP NOT ASSIGNED",
            attendance_enabled=False,
            active_activities=[],
            next_activity=next_act,
            remaining_minutes=0,
            **base,
        )
    else:
        enriched = [_enrich_activity(a, default_room, cur_t, today) for a in matching]

    any_att_enabled = any(bool(a.get("attendance_enabled", False)) for a in enriched)
    rem = max((a["remaining_minutes"] for a in enriched), default=0)

    return ActiveLectureResolution(
        status="in_progress",
        label="IN PROGRESS",
        attendance_enabled=any_att_enabled,
        active_activities=enriched,
        next_activity=next_act,
        remaining_minutes=rem,
        **base,
    )


def validate_no_overlap(
    existing_activities: list[dict[str, Any]],
    candidate: dict[str, Any],
    ignore_id: str | None = None,
) -> tuple[bool, str | None]:
    """Ensure a new/edited timetable entry does not overlap existing ones for the same subgroup."""
    cand_day = int(candidate["day_of_week"])
    cand_start = parse_time_str(candidate["start_time"])
    cand_end = parse_time_str(candidate["end_time"])
    if cand_end <= cand_start:
        return False, "End time must be after start time."

    cand_sg = (candidate.get("subgroup_code") or "").upper().strip() or None

    for row in existing_activities:
        if ignore_id and str(row.get("id")) == str(ignore_id):
            continue
        if not row.get("is_active", True):
            continue
        if int(row["day_of_week"]) != cand_day:
            continue
        row_start = parse_time_str(row["start_time"])
        row_end = parse_time_str(row["end_time"])
        overlaps = cand_start < row_end and cand_end > row_start
        if not overlaps:
            continue
        row_sg = (row.get("subgroup_code") or "").upper().strip() or None
        # B1 and B2 are explicitly allowed to run in parallel
        if cand_sg and row_sg and cand_sg != row_sg:
            continue
        return (
            False,
            f"Overlaps with '{row.get('activity_name')}' ({row.get('start_time')}–{row.get('end_time')}, subgroup={row_sg or 'ALL'})",
        )
    return True, None


def compute_observation_schedule(
    session_date: date,
    start_time_val: str | time,
    end_time_val: str | time,
    interval_minutes: int = 5,
    tz_name: str = "Asia/Kolkata",
) -> list[datetime]:
    """Generate deterministic observation timestamps starting right at session start."""
    tz = Clock(tz_name=tz_name).tz
    s_t = parse_time_str(start_time_val)
    e_t = parse_time_str(end_time_val)
    start_dt = datetime.combine(session_date, s_t, tzinfo=tz)
    end_dt = datetime.combine(session_date, e_t, tzinfo=tz)
    interval = max(1, int(interval_minutes))
    slots: list[datetime] = []
    cur = start_dt
    while cur < end_dt:
        slots.append(cur)
        cur += timedelta(minutes=interval)
    return slots
