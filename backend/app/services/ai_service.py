"""Backend service facade wrapping the decoupled `ai_engine` package.

Models are loaded ONCE at startup and reused across requests so frames never
trigger repeated model initialization.
"""

from __future__ import annotations

import logging
import sys
import time
from pathlib import Path
from typing import Any

import numpy as np

# Ensure workspace root is importable for `ai_engine`
ROOT_DIR = Path(__file__).resolve().parents[3]
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from ai_engine.camera.manager import CameraManager, discover_cameras
from ai_engine.examination.monitor import ExaminationMonitorState
from ai_engine.examination.phone_detector import PhoneObjectDetector
from ai_engine.face_detection.detector import MultiFaceDetector
from ai_engine.face_recognition.embedder import FaceRecognizer
from ai_engine.head_pose.estimator import HeadPoseEstimator
from ai_engine.utils.encryption import BiometricCipher
from ai_engine.utils.image_quality import evaluate_image_quality

from app.core.config import get_settings

logger = logging.getLogger(__name__)


class AIService:
    def __init__(self) -> None:
        settings = get_settings()
        self.settings = settings
        self.camera_manager = CameraManager()
        self.detector = MultiFaceDetector(
            models_dir=settings.ai_models_dir,
            min_confidence=settings.face_detection_min_confidence,
            min_face_size_px=settings.min_face_size_px,
        )
        self.recognizer = FaceRecognizer(
            backend=settings.face_recognition_backend,
            models_dir=settings.ai_models_dir,
            similarity_threshold=settings.face_similarity_threshold,
        )
        self.head_pose = HeadPoseEstimator(
            yaw_threshold=20.0,
            pitch_up_threshold=18.0,
            pitch_down_threshold=14.0,
            detector=self.detector,
        )
        self.phone_detector = PhoneObjectDetector(
            models_dir=settings.ai_models_dir,
            phone_confidence=0.38,
            person_confidence=0.45,
        )
        self.cipher = BiometricCipher(settings.biometric_encryption_key or None)
        self._exam_monitors: dict[str, ExaminationMonitorState] = {}

    def status(self) -> dict[str, Any]:
        return {
            "face_detector_backend": self.detector.backend_name,
            "face_recognizer": self.recognizer.model_info,
            "head_pose_backend": self.head_pose.backend_name,
            "head_pose_ready": self.head_pose.is_ready,
            "phone_detector": self.phone_detector.model_info,
            "phone_detector_ready": self.phone_detector.is_ready,
            "biometric_encryption_configured": self.cipher.is_configured,
            "exam_video_recording_enabled": self.settings.enable_exam_video_recording,
        }

    def list_hardware_cameras(self, max_index: int = 6) -> list[dict[str, Any]]:
        return [cam.__dict__ for cam in discover_cameras(max_index=max_index)]

    def get_exam_monitor(
        self,
        exam_session_id: str,
        sustained_seconds: float | None = None,
        cooldown_seconds: float | None = None,
    ) -> ExaminationMonitorState:
        if exam_session_id not in self._exam_monitors:
            self._exam_monitors[exam_session_id] = ExaminationMonitorState(
                sustained_seconds=sustained_seconds if sustained_seconds is not None else 2.0,
                face_missing_seconds=2.5,
                cooldown_seconds=cooldown_seconds if cooldown_seconds is not None else 12.0,
            )
        return self._exam_monitors[exam_session_id]

    def reset_exam_monitor(self, exam_session_id: str) -> None:
        self._exam_monitors.pop(exam_session_id, None)

    def analyze_examination_frame(
        self,
        frame: np.ndarray,
        *,
        exam_session_id: str,
        run_phone_detection: bool = True,
        yaw_threshold: float = 20.0,
        pitch_down_threshold: float = 14.0,
        phone_confidence: float = 0.38,
        sustained_seconds: float = 2.0,
        cooldown_seconds: float = 12.0,
    ) -> dict[str, Any]:
        """Run one fast examination frame pass: YuNet face + head pose + YOLOv8n phone detection."""
        t0 = time.perf_counter()
        monitor = self.get_exam_monitor(
            exam_session_id,
            sustained_seconds=sustained_seconds,
            cooldown_seconds=cooldown_seconds,
        )
        monitor.sustained_seconds = sustained_seconds
        monitor.cooldown_seconds = cooldown_seconds

        # Single face detection pass reused by head pose & proximity check
        faces = self.detector.detect(frame, min_confidence=0.45) if self.detector.backend_name != "unavailable" else []
        poses = self.head_pose.estimate(
            frame,
            faces=faces,
            yaw_threshold=yaw_threshold,
            pitch_up_threshold=18.0,
            pitch_down_threshold=pitch_down_threshold,
        )
        face_bboxes = [f.bbox for f in faces]

        phones = []
        persons = []
        if run_phone_detection and self.phone_detector.is_ready:
            phones, persons = self.phone_detector.detect(
                frame,
                phone_confidence=phone_confidence,
                face_bboxes=face_bboxes,
            )

        pending_alerts = []
        # Phone alerts (HIGH severity)
        for ph in phones:
            pending_alerts.extend(
                monitor.record_phone_detection("room-phone", ph.confidence, ph.bbox)
            )

        # Head pose / face missing / multiple faces / frequent movement alerts
        if not poses:
            pending_alerts.extend(
                monitor.update(
                    "face-0",
                    "face_not_visible",
                    0.0,
                    0.0,
                    0.0,
                    0.8,
                    0,
                    person_count=len(persons),
                )
            )
        else:
            for idx, pose in enumerate(poses):
                pending_alerts.extend(
                    monitor.update(
                        f"face-{idx}",
                        pose.orientation,
                        pose.yaw,
                        pose.pitch,
                        pose.roll,
                        pose.confidence,
                        pose.faces_count,
                        person_count=len(persons),
                    )
                )

        elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 1)
        return {
            "head_pose_ready": self.head_pose.is_ready,
            "head_pose_backend": self.head_pose.backend_name,
            "phone_detector_ready": self.phone_detector.is_ready,
            "phone_detector_backend": self.phone_detector.backend_name,
            "faces_count": len(faces),
            "persons_count": len(persons),
            "poses": [p.__dict__ for p in poses],
            "phones": [p.__dict__ for p in phones],
            "recent_direction_switches": monitor.total_switches_recent,
            "pending_alerts": pending_alerts,
            "inference_ms": elapsed_ms,
        }

    def process_attendance_frame(
        self,
        frame: np.ndarray,
        gallery: dict[str, np.ndarray],
        threshold: float | None = None,
    ) -> dict[str, Any]:
        quality = evaluate_image_quality(frame, min_blur_variance=self.settings.min_blur_variance)
        faces = self.detector.detect(frame)

        if not self.recognizer.is_ready or not gallery:
            return {
                "quality": quality.__dict__,
                "detector_backend": self.detector.backend_name,
                "recognizer_ready": self.recognizer.is_ready,
                "recognizer_backend": self.recognizer.backend_name,
                "faces_detected": len(faces),
                "faces_recognized": 0,
                "unknown_faces": len(faces),
                "matches": [],
                "status": "model_unavailable" if not self.recognizer.is_ready else "valid",
            }

        matches = self.recognizer.recognize_faces(frame, faces, gallery, threshold=threshold)
        recognized = [m for m in matches if m.is_known and m.student_id]
        unknown = [m for m in matches if not m.is_known]
        avg_conf = (
            round(sum(m.similarity for m in recognized) / len(recognized), 4)
            if recognized
            else None
        )
        return {
            "quality": quality.__dict__,
            "detector_backend": self.detector.backend_name,
            "recognizer_ready": True,
            "recognizer_backend": self.recognizer.backend_name,
            "faces_detected": len(faces),
            "faces_recognized": len(recognized),
            "unknown_faces": len(unknown),
            "average_confidence": avg_conf,
            "matches": [m.__dict__ for m in matches],
            "status": "valid" if quality.is_acceptable else "low_quality",
        }

    def shutdown(self) -> None:
        self.camera_manager.stop_all()


ai_service = AIService()
