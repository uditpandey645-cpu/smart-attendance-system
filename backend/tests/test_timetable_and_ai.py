"""Comprehensive Automated Tests for PresentX Timetable, Attendance & AI Engine.

Covers ALL 8 required test scenarios + additional validations using a mockable
Asia/Kolkata clock, with zero hardcoded fake production data.
"""

from __future__ import annotations

import sys
from datetime import date, datetime
from pathlib import Path

import numpy as np
from cryptography.fernet import Fernet

ROOT_DIR = Path(__file__).resolve().parents[2]
BACKEND_DIR = ROOT_DIR / "backend"
for p in (str(ROOT_DIR), str(BACKEND_DIR)):
    if p not in sys.path:
        sys.path.insert(0, p)

from ai_engine.attendance.engine import calculate_student_attendance
from ai_engine.examination.monitor import ExaminationMonitorState
from ai_engine.face_recognition.embedder import cosine_similarity
from ai_engine.head_pose.estimator import classify_orientation
from ai_engine.utils.encryption import BiometricCipher, BiometricEncryptionError
from ai_engine.utils.image_quality import evaluate_image_quality

from app.core.clock import Clock, get_app_tz
from app.services.timetable_engine import (
    build_official_itm_seed_activities,
    build_session_dedup_key,
    compute_observation_schedule,
    resolve_active_lecture,
    validate_no_overlap,
)

IST = get_app_tz("Asia/Kolkata")
ACTS = build_official_itm_seed_activities()


def ist(year: int, month: int, day: int, hour: int, minute: int) -> datetime:
    return datetime(year, month, day, hour, minute, 0, tzinfo=IST)


# 2026-09-07 is Monday (official effective date from ITM Gwalior timetable)
def test_scenario_1_monday_11_15_continuous_lab_subgroups():
    clk = Clock()
    clk.set_fixed(ist(2026, 9, 7, 11, 15))

    res_b1 = resolve_active_lecture(ACTS, clock=clk, subgroup_code="B1")
    res_b2 = resolve_active_lecture(ACTS, clock=clk, subgroup_code="B2")
    res_missing = resolve_active_lecture(ACTS, clock=clk, subgroup_code=None, require_subgroup_for_parallel=True)

    assert res_b1.status == "in_progress"
    assert len(res_b1.active_activities) == 1
    assert res_b1.active_activities[0]["activity_name"] == "DSA LAB"
    assert res_b1.active_activities[0]["subject_code"] == "CS 303"
    assert res_b1.active_activities[0]["faculty_name"] is None  # Lab faculty must stay NULL
    assert res_b1.active_activities[0]["duration_minutes"] == 100
    assert res_b1.active_activities[0]["expected_observations"] == 20
    assert "Period 1" in res_b1.active_activities[0]["period_label"]

    assert res_b2.status == "in_progress"
    assert len(res_b2.active_activities) == 1
    assert res_b2.active_activities[0]["activity_name"] == "EC Shannon Block"
    assert res_b2.active_activities[0]["subject_code"] == "CS 304"
    assert res_b2.active_activities[0]["faculty_name"] is None

    # Missing subgroup must NEVER guess
    assert res_missing.status == "subgroup_not_assigned"
    assert res_missing.label == "SUBGROUP NOT ASSIGNED"
    assert res_missing.attendance_enabled is False


def test_scenario_2_monday_12_00_same_continuous_session_no_duplicate():
    mon_date = date(2026, 9, 7)
    r_1115 = resolve_active_lecture(ACTS, now=ist(2026, 9, 7, 11, 15), subgroup_code="B1")
    r_1200 = resolve_active_lecture(ACTS, now=ist(2026, 9, 7, 12, 0), subgroup_code="B1")

    a1 = r_1115.active_activities[0]
    a2 = r_1200.active_activities[0]

    assert a1["continuous_group_key"] == a2["continuous_group_key"] == "MON_1100_1240_LAB"
    assert build_session_dedup_key(mon_date, "sec-d", a1) == build_session_dedup_key(mon_date, "sec-d", a2)
    assert "Period 2" in a2["period_label"]


def test_scenario_3_monday_14_30_lunch_break_no_attendance():
    res = resolve_active_lecture(ACTS, now=ist(2026, 9, 7, 14, 30))
    assert res.status == "lunch_break"
    assert res.label == "LUNCH BREAK"
    assert res.attendance_enabled is False


def test_scenario_4_tuesday_12_00_maths_cs302():
    res = resolve_active_lecture(ACTS, now=ist(2026, 9, 8, 12, 0))
    assert res.status == "in_progress"
    act = res.active_activities[0]
    assert act["activity_name"] == "MATHS"
    assert act["subject_code"] == "CS 302"
    assert act["faculty_name"] == "Mr. P. S. Tomar"
    assert act["classroom"] == "CR 304"
    assert act["period_label"] == "Period 2"


def test_scenario_5_wednesday_16_00_continuous_lab():
    b1 = resolve_active_lecture(ACTS, now=ist(2026, 9, 9, 16, 0), subgroup_code="B1")
    b2 = resolve_active_lecture(ACTS, now=ist(2026, 9, 9, 16, 0), subgroup_code="B2")
    assert b1.active_activities[0]["activity_name"] == "Python Lab"
    assert b1.active_activities[0]["subject_code"] == "CS 306"
    assert b1.active_activities[0]["duration_minutes"] == 100
    assert b1.active_activities[0]["faculty_name"] is None
    assert "Period 6" in b1.active_activities[0]["period_label"]

    assert b2.active_activities[0]["activity_name"] == "DSA LAB"
    assert b2.active_activities[0]["subject_code"] == "CS 303"
    assert b2.active_activities[0]["duration_minutes"] == 100


def test_scenario_6_thursday_15_00_continuous_lab():
    b1 = resolve_active_lecture(ACTS, now=ist(2026, 9, 10, 15, 0), subgroup_code="B1")
    b2 = resolve_active_lecture(ACTS, now=ist(2026, 9, 10, 15, 0), subgroup_code="B2")
    assert b1.active_activities[0]["activity_name"] == "Network Lab"
    assert b1.active_activities[0]["duration_minutes"] == 100
    assert b1.active_activities[0]["faculty_name"] is None
    assert "Period 5" in b1.active_activities[0]["period_label"]

    assert b2.active_activities[0]["activity_name"] == "Python Lab"
    assert b2.active_activities[0]["duration_minutes"] == 100


def test_scenario_7_friday_16_00_and_16_30_pbl_continuous():
    r_1600 = resolve_active_lecture(ACTS, now=ist(2026, 9, 11, 16, 0))
    r_1630 = resolve_active_lecture(ACTS, now=ist(2026, 9, 11, 16, 30))
    a1 = r_1600.active_activities[0]
    a2 = r_1630.active_activities[0]

    assert a1["activity_name"] == "PBL"
    assert a1["faculty_name"] == "Ms. Smriti Bhadoriya"
    assert a1["duration_minutes"] == 100
    assert build_session_dedup_key(date(2026, 9, 11), "sec-d", a1) == build_session_dedup_key(date(2026, 9, 11), "sec-d", a2)


def test_scenario_8_saturday_niwd_no_attendance():
    res = resolve_active_lecture(ACTS, now=ist(2026, 9, 12, 12, 0))
    assert res.status == "niwd"
    assert "NIWD" in res.label
    assert res.attendance_enabled is False


def test_additional_room_and_boundary_validations():
    # Monday 12:40 MATHS in NRB 108
    r_mon_maths = resolve_active_lecture(ACTS, now=ist(2026, 9, 7, 12, 40))
    assert r_mon_maths.active_activities[0]["activity_name"] == "MATHS"
    assert r_mon_maths.active_activities[0]["classroom"] == "NRB 108"

    # Monday 13:30 DS in NRB 108
    r_mon_ds = resolve_active_lecture(ACTS, now=ist(2026, 9, 7, 13, 30))
    assert r_mon_ds.active_activities[0]["activity_name"] == "DS"
    assert r_mon_ds.active_activities[0]["classroom"] == "NRB 108"

    # Tuesday 14:50 subgroup lab
    r_tue_b1 = resolve_active_lecture(ACTS, now=ist(2026, 9, 8, 14, 50), subgroup_code="B1")
    r_tue_b2 = resolve_active_lecture(ACTS, now=ist(2026, 9, 8, 14, 50), subgroup_code="B2")
    assert r_tue_b1.active_activities[0]["activity_name"] == "EC Shannon Block"
    assert r_tue_b2.active_activities[0]["activity_name"] == "Network Lab"

    # Wednesday 14:50 EEES
    r_wed_eees = resolve_active_lecture(ACTS, now=ist(2026, 9, 9, 14, 50))
    assert r_wed_eees.active_activities[0]["activity_name"] == "EEES"
    assert r_wed_eees.active_activities[0]["faculty_name"] == "Dr. Prabha Dixit"

    # Thursday 11:30 DCS in NRB 106
    r_thu_dcs = resolve_active_lecture(ACTS, now=ist(2026, 9, 10, 11, 30))
    assert r_thu_dcs.active_activities[0]["activity_name"] == "DCS"
    assert r_thu_dcs.active_activities[0]["classroom"] == "NRB 106"

    # Friday 17:20 NO ACTIVE LECTURE
    r_end = resolve_active_lecture(ACTS, now=ist(2026, 9, 11, 17, 20))
    assert r_end.status == "no_active_lecture"
    assert r_end.label == "NO ACTIVE LECTURE"
    assert r_end.attendance_enabled is False


def test_observation_schedule_counts():
    lecture_slots = compute_observation_schedule(date(2026, 9, 8), "11:50:00", "12:40:00", interval_minutes=5)
    lab_slots = compute_observation_schedule(date(2026, 9, 7), "11:00:00", "12:40:00", interval_minutes=5)
    assert len(lecture_slots) == 10
    assert len(lab_slots) == 20


def test_overlap_validation_allows_parallel_b1_b2_and_blocks_conflicts():
    ok_conflict, msg = validate_no_overlap(
        ACTS,
        {"day_of_week": 2, "start_time": "12:00:00", "end_time": "12:50:00", "subgroup_code": None, "activity_name": "TEST"},
    )
    assert ok_conflict is False
    assert "MATHS" in (msg or "")

    # Allowing B3 parallel with B1/B2 should pass
    ok_parallel, _ = validate_no_overlap(
        ACTS,
        {"day_of_week": 1, "start_time": "11:00:00", "end_time": "12:40:00", "subgroup_code": "B3", "activity_name": "TEST LAB"},
    )
    assert ok_parallel is True


def test_attendance_calculation_rules():
    # In-progress with 1 missed frame stays pending rather than prematurely marking absent
    mid = calculate_student_attendance("s1", successful_observations=0, valid_observations=1, expected_observations=10, threshold_percent=75.0, is_finalized=False)
    assert mid.status == "pending"

    # 8/10 = 80% >= 75% -> present
    ok = calculate_student_attendance("s1", successful_observations=8, valid_observations=10, expected_observations=10, threshold_percent=75.0, is_finalized=True)
    assert ok.attendance_percentage == 80.0
    assert ok.status == "present"

    # Finalized 6/10 = 60% < 75% -> absent
    low = calculate_student_attendance("s1", successful_observations=6, valid_observations=10, expected_observations=10, threshold_percent=75.0, is_finalized=True)
    assert low.attendance_percentage == 60.0
    assert low.status == "absent"


def test_biometric_cipher_and_cosine_similarity():
    key = Fernet.generate_key().decode("utf-8")
    cipher = BiometricCipher(key)
    vec = np.linspace(-1.0, 1.0, 128, dtype=np.float32)
    encrypted = cipher.encrypt_embedding(vec, model_name="opencv_sface_2021dec", metadata={"student_id": "abc"})
    dec_vec, model, meta = cipher.decrypt_embedding(encrypted)

    assert model == "opencv_sface_2021dec"
    assert meta["student_id"] == "abc"
    assert cosine_similarity(vec, dec_vec) > 0.9999

    unconfigured = BiometricCipher(None)
    raised = False
    try:
        unconfigured.encrypt_embedding(vec, model_name="test")
    except BiometricEncryptionError:
        raised = True
    assert raised, "Expected BiometricEncryptionError when key is missing"


def test_head_pose_orientation_and_exam_monitor_cooldown():
    assert classify_orientation(0, 0) == "forward"
    assert classify_orientation(-35, 0) == "left"
    assert classify_orientation(35, 0) == "right"
    assert classify_orientation(0, -30) == "down"
    assert classify_orientation(0, 30) == "up"

    monitor = ExaminationMonitorState(sustained_seconds=4.0, cooldown_seconds=30.0, smoothing_window_seconds=2.0)
    # Initial glance left -> no alert yet
    assert monitor.update("f1", "left", -35, 0, 0, 0.9, 1, now=100.0) == []
    assert monitor.update("f1", "left", -35, 0, 0, 0.9, 1, now=102.0) == []
    # Sustained >= 4s -> triggers one indicator alert
    alerts = monitor.update("f1", "left", -35, 0, 0, 0.9, 1, now=104.5)
    assert len(alerts) == 1
    assert alerts[0].alert_category == "sustained_left_orientation"
    # Within cooldown -> sustained_left_orientation is suppressed
    mid_alerts = monitor.update("f1", "left", -35, 0, 0, 0.9, 1, now=110.0)
    assert all(a.alert_category != "sustained_left_orientation" for a in mid_alerts)
    # After cooldown -> sustained gaze again triggers alert cleanly (no stale timer jump)
    monitor.update("f1", "left", -35, 0, 0, 0.9, 1, now=135.0)
    monitor.update("f1", "left", -35, 0, 0, 0.9, 1, now=137.0)
    alerts2 = monitor.update("f1", "left", -35, 0, 0, 0.9, 1, now=139.5)
    assert any(a.alert_category == "sustained_left_orientation" for a in alerts2)


def test_image_quality_checker():
    blank = np.zeros((360, 640, 3), dtype=np.uint8)
    metrics = evaluate_image_quality(blank)
    assert metrics.is_acceptable is False
    assert "too_dark" in metrics.issues
