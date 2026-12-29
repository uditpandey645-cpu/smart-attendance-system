"""Real automated tests for ALL Examination Monitoring & Phone Detection scenarios."""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np

ROOT_DIR = Path(__file__).resolve().parents[2]
BACKEND_DIR = ROOT_DIR / "backend"
for p in (str(ROOT_DIR), str(BACKEND_DIR)):
    if p not in sys.path:
        sys.path.insert(0, p)

from ai_engine.examination.monitor import ExaminationMonitorState
from ai_engine.examination.phone_detector import PhoneObjectDetector
from ai_engine.face_detection.detector import MultiFaceDetector
from ai_engine.head_pose.estimator import HeadPoseEstimator, classify_orientation, estimate_pose_from_yunet_landmarks


def test_yunet_landmarks_orientation_angles():
    # Centered frontal face landmarks: RE, LE, Nose, RM, LM
    frontal = np.array([[100, 100], [180, 100], [140, 144], [110, 180], [170, 180]], dtype=np.float32)
    yaw, pitch, roll = estimate_pose_from_yunet_landmarks(frontal)
    assert classify_orientation(yaw, pitch) == "forward", f"Expected forward, got {(yaw, pitch)}"

    # Nose shifted left (student looking left)
    left = np.array([[100, 100], [180, 100], [112, 144], [110, 180], [170, 180]], dtype=np.float32)
    yaw_l, pitch_l, _ = estimate_pose_from_yunet_landmarks(left)
    assert yaw_l < -20 and classify_orientation(yaw_l, pitch_l) == "left"

    # Nose shifted right (student looking right)
    right = np.array([[100, 100], [180, 100], [168, 144], [110, 180], [170, 180]], dtype=np.float32)
    yaw_r, pitch_r, _ = estimate_pose_from_yunet_landmarks(right)
    assert yaw_r > 20 and classify_orientation(yaw_r, pitch_r) == "right"

    # Nose shifted downward (looking down at notes / phone)
    down = np.array([[100, 100], [180, 100], [140, 166], [110, 180], [170, 180]], dtype=np.float32)
    yaw_d, pitch_d, _ = estimate_pose_from_yunet_landmarks(down)
    assert pitch_d < -14 and classify_orientation(yaw_d, pitch_d) == "down"


def test_exam_scenario_1_left_and_2_right_and_escalation():
    m = ExaminationMonitorState(sustained_seconds=2.0, cooldown_seconds=10.0, smoothing_window_seconds=1.0)
    # Brief glance left (<2s) must NOT alert
    assert m.update("f0", "left", -30, 0, 0, 0.9, 1, now=1.0) == []
    assert m.update("f0", "forward", 0, 0, 0, 0.9, 1, now=2.0) == []
    # Sustained left (>=2s) -> LOW alert
    assert m.update("f0", "left", -30, 0, 0, 0.9, 1, now=10.0) == []
    a1 = m.update("f0", "left", -30, 0, 0, 0.9, 1, now=12.5)
    assert len(a1) == 1 and a1[0].alert_category == "sustained_left_orientation" and a1[0].severity == "low"
    # Repeated left after cooldown -> escalates to MEDIUM
    m.update("f0", "left", -30, 0, 0, 0.9, 1, now=24.0)
    a2 = m.update("f0", "left", -30, 0, 0, 0.9, 1, now=26.5)
    assert len(a2) == 1 and a2[0].severity == "medium"

    # Sustained right -> alert
    m2 = ExaminationMonitorState(sustained_seconds=2.0, cooldown_seconds=10.0)
    assert m2.update("f0", "right", 32, 0, 0, 0.9, 1, now=1.0) == []
    assert m2.update("f0", "right", 32, 0, 0, 0.9, 1, now=2.0) == []
    ar = m2.update("f0", "right", 32, 0, 0, 0.9, 1, now=3.5)
    assert any(x.alert_category == "sustained_right_orientation" for x in ar)


def test_exam_scenario_3_prolonged_down():
    m = ExaminationMonitorState(sustained_seconds=2.0, cooldown_seconds=10.0)
    assert m.update("f0", "down", 0, -25, 0, 0.9, 1, now=1.0) == []
    assert m.update("f0", "down", 0, -25, 0, 0.9, 1, now=2.0) == []
    ad = m.update("f0", "down", 0, -25, 0, 0.9, 1, now=3.5)
    assert len(ad) == 1 and ad[0].alert_category == "sustained_downward_orientation" and ad[0].severity == "medium"


def test_exam_scenario_4_mobile_phone_alert():
    m = ExaminationMonitorState(sustained_seconds=2.0, cooldown_seconds=10.0)
    ap = m.record_phone_detection("room-phone", confidence=0.72, bbox=(120, 80, 90, 140), now=5.0)
    assert len(ap) == 1 and ap[0].alert_category == "mobile_phone_detected" and ap[0].severity == "high"
    # Cooldown suppresses duplicate phone flood
    assert m.record_phone_detection("room-phone", confidence=0.75, bbox=(120, 80, 90, 140), now=6.0) == []


def test_exam_scenario_5_face_missing_and_6_multiple_faces():
    m = ExaminationMonitorState(sustained_seconds=2.0, face_missing_seconds=2.5, cooldown_seconds=10.0)
    assert m.update("f0", "face_not_visible", 0, 0, 0, 0.8, 0, now=1.0) == []
    assert m.update("f0", "face_not_visible", 0, 0, 0, 0.8, 0, now=2.5) == []
    af = m.update("f0", "face_not_visible", 0, 0, 0, 0.8, 0, now=4.0)
    assert any(x.alert_category == "face_not_visible" and x.severity == "medium" for x in af)

    am = m.update("f0", "forward", 0, 0, 0, 0.9, 2, now=20.0)
    assert any(x.alert_category == "multiple_faces_detected" and x.severity == "high" for x in am)


def test_exam_scenario_7_frequent_head_movement_and_normal_no_alert():
    m = ExaminationMonitorState(sustained_seconds=3.0, cooldown_seconds=10.0, frequent_movement_switches=4, frequent_movement_window_seconds=15.0)
    # Normal steady forward gaze -> zero alerts
    for t in [1.0, 2.0, 3.0, 4.0, 5.0]:
        assert m.update("f0", "forward", 2, 1, 0, 0.9, 1, now=t) == []

    # Rapid suspicious switching L -> R -> D -> L inside 6 seconds
    alerts = []
    for t, label in [(10.0, "left"), (11.5, "right"), (13.0, "down"), (14.5, "left")]:
        alerts.extend(m.update("f0", label, 0, 0, 0, 0.9, 1, now=t))
    assert any(x.alert_category == "frequent_head_movement" and x.severity == "medium" for x in alerts)


def test_real_onnx_models_load_and_run_inference():
    models_dir = ROOT_DIR / "models"
    det = MultiFaceDetector(models_dir=models_dir)
    assert det.backend_name == "opencv_yunet"
    hp = HeadPoseEstimator(detector=det)
    assert hp.is_ready and hp.backend_name == "opencv_yunet_landmarks"
    pd = PhoneObjectDetector(models_dir=models_dir)
    assert pd.is_ready and pd.backend_name == "yolov8n_onnxruntime"

    # Real inference pass on a blank 640x480 frame must return 0 phones & 0 faces (zero fake detections!)
    blank = np.zeros((480, 640, 3), dtype=np.uint8)
    phones, persons = pd.detect(blank)
    poses = hp.estimate(blank)
    assert phones == [] and persons == [] and poses == []
