"""Head-pose estimation supporting BOTH MediaPipe Face Mesh AND OpenCV YuNet 5-point landmarks.

Outputs yaw, pitch, roll angles (degrees), normalized bounding box, and orientation:
  forward | left | right | up | down | face_not_visible

YuNet landmarks order:
  0: right eye center (viewer's left)
  1: left eye center (viewer's right)
  2: nose tip
  3: right mouth corner
  4: left mouth corner
"""

from __future__ import annotations

import logging
import math
from dataclasses import dataclass
from typing import Any

import cv2
import numpy as np

from ai_engine.face_detection.detector import DetectedFace, MultiFaceDetector

logger = logging.getLogger(__name__)


@dataclass
class HeadPoseResult:
    orientation: str  # forward | left | right | up | down
    yaw: float        # negative = looking left (from viewer/mirror camera perspective), positive = right
    pitch: float      # negative = looking down, positive = looking up
    roll: float       # tilt angle in degrees
    confidence: float
    faces_count: int
    backend: str
    bbox: tuple[int, int, int, int] = (0, 0, 0, 0)
    is_looking_away: bool = False


def classify_orientation(
    yaw: float,
    pitch: float,
    yaw_threshold: float = 20.0,
    pitch_up_threshold: float = 18.0,
    pitch_down_threshold: float = 14.0,
) -> str:
    # Prioritize clear downward pitch (looking down at phone/notes) and clear left/right yaw
    if abs(yaw) >= yaw_threshold and abs(yaw) >= abs(pitch) * 0.9:
        return "left" if yaw < 0 else "right"
    if pitch <= -pitch_down_threshold:
        return "down"
    if pitch >= pitch_up_threshold:
        return "up"
    if yaw <= -yaw_threshold:
        return "left"
    if yaw >= yaw_threshold:
        return "right"
    return "forward"


def estimate_pose_from_yunet_landmarks(landmarks: np.ndarray) -> tuple[float, float, float]:
    """Stable, scale-invariant geometric yaw/pitch/roll from YuNet 5 facial landmarks.

    Unlike raw RQDecomp3x3 Euler angles (which can flip ±180°), these normalized
    landmark ratios behave smoothly and reliably across webcams.
    """
    re = landmarks[0].astype(np.float64)   # viewer-left eye
    le = landmarks[1].astype(np.float64)   # viewer-right eye
    nose = landmarks[2].astype(np.float64)
    rm = landmarks[3].astype(np.float64)   # viewer-left mouth corner
    lm = landmarks[4].astype(np.float64)   # viewer-right mouth corner

    eye_mid = (re + le) / 2.0
    mouth_mid = (rm + lm) / 2.0
    eye_vec = le - re
    inter_eye = max(float(np.linalg.norm(eye_vec)), 1.0)
    eye_to_mouth = max(float(np.linalg.norm(mouth_mid - eye_mid)), 1.0)

    # Roll from eye-line tilt
    roll_deg = math.degrees(math.atan2(eye_vec[1], eye_vec[0]))

    # Rotate nose offset into eye-aligned frame so roll doesn't pollute yaw/pitch
    ux = eye_vec / inter_eye
    uy = np.array([-ux[1], ux[0]])
    if float(np.dot(mouth_mid - eye_mid, uy)) < 0:
        uy = -uy

    nose_rel = nose - eye_mid
    nose_x = float(np.dot(nose_rel, ux))
    nose_y = float(np.dot(nose_rel, uy))

    # Yaw ratio: 0.0 when centered, negative when nose shifts left (viewer's left), positive when right
    # Note: mirrored camera shows viewer-left = user turning left or right depending on mirror;
    # we keep consistent camera-space signs and calibrate against neutral ~0.0.
    yaw_ratio = nose_x / (inter_eye * 0.5)
    yaw_deg = float(np.clip(yaw_ratio * 52.0, -75.0, 75.0))

    # Pitch ratio: neutral nose sits ~0.55 of the way from eyes to mouth
    # Looking down pushes nose closer to mouth (ratio rises toward 0.80+)
    # Looking up pulls nose closer to eyes (ratio drops toward 0.30-)
    pitch_ratio = (nose_y / eye_to_mouth) - 0.54
    pitch_deg = float(np.clip(-pitch_ratio * 82.0, -60.0, 60.0))

    return round(yaw_deg, 2), round(pitch_deg, 2), round(roll_deg, 2)


class HeadPoseEstimator:
    """Estimates multi-person head pose using MediaPipe Face Mesh (preferred) or OpenCV YuNet 5-point landmarks."""

    def __init__(
        self,
        yaw_threshold: float = 20.0,
        pitch_up_threshold: float = 18.0,
        pitch_down_threshold: float = 14.0,
        detector: MultiFaceDetector | None = None,
    ) -> None:
        self.yaw_threshold = yaw_threshold
        self.pitch_up_threshold = pitch_up_threshold
        self.pitch_down_threshold = pitch_down_threshold
        self._detector = detector
        self._face_mesh: Any = None
        self._backend = "unavailable"
        self._init_backend()

    @property
    def backend_name(self) -> str:
        return self._backend

    @property
    def is_ready(self) -> bool:
        return self._backend != "unavailable"

    def set_detector(self, detector: MultiFaceDetector) -> None:
        self._detector = detector
        if self._backend == "unavailable" and detector.backend_name == "opencv_yunet":
            self._backend = "opencv_yunet_landmarks"

    def _init_backend(self) -> None:
        # 1. MediaPipe Face Mesh (when available)
        try:
            import mediapipe as mp  # type: ignore

            if hasattr(mp, "solutions") and hasattr(mp.solutions, "face_mesh"):
                self._face_mesh = mp.solutions.face_mesh.FaceMesh(
                    static_image_mode=False,
                    max_num_faces=10,
                    refine_landmarks=True,
                    min_detection_confidence=0.5,
                    min_tracking_confidence=0.5,
                )
                self._backend = "mediapipe_face_mesh"
                return
        except Exception as exc:
            logger.debug("MediaPipe Face Mesh unavailable: %s", exc)

        # 2. Native OpenCV YuNet 5-point landmark head-pose (works on Python 3.14 + OpenCV 5.x!)
        if self._detector is not None and self._detector.backend_name == "opencv_yunet":
            self._backend = "opencv_yunet_landmarks"
            return

        self._backend = "unavailable"

    def estimate(
        self,
        frame: np.ndarray,
        faces: list[DetectedFace] | None = None,
        yaw_threshold: float | None = None,
        pitch_up_threshold: float | None = None,
        pitch_down_threshold: float | None = None,
    ) -> list[HeadPoseResult]:
        if frame is None or frame.size == 0 or not self.is_ready:
            return []

        yt = self.yaw_threshold if yaw_threshold is None else yaw_threshold
        put = self.pitch_up_threshold if pitch_up_threshold is None else pitch_up_threshold
        pdt = self.pitch_down_threshold if pitch_down_threshold is None else pitch_down_threshold

        # MediaPipe path
        if self._backend == "mediapipe_face_mesh" and self._face_mesh is not None:
            h, w = frame.shape[:2]
            rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
            out = self._face_mesh.process(rgb)
            if not out or not out.multi_face_landmarks:
                return []
            count = len(out.multi_face_landmarks)
            results: list[HeadPoseResult] = []
            for lm in out.multi_face_landmarks:
                pts5 = np.array(
                    [
                        (lm.landmark[33].x * w, lm.landmark[33].y * h),
                        (lm.landmark[263].x * w, lm.landmark[263].y * h),
                        (lm.landmark[1].x * w, lm.landmark[1].y * h),
                        (lm.landmark[61].x * w, lm.landmark[61].y * h),
                        (lm.landmark[291].x * w, lm.landmark[291].y * h),
                    ],
                    dtype=np.float64,
                )
                xs = [p.x * w for p in lm.landmark]
                ys = [p.y * h for p in lm.landmark]
                bx, by = int(max(0, min(xs))), int(max(0, min(ys)))
                bw, bh = int(max(0, max(xs) - bx)), int(max(0, max(ys) - by))
                yaw, pitch, roll = estimate_pose_from_yunet_landmarks(pts5)
                orientation = classify_orientation(yaw, pitch, yt, put, pdt)
                results.append(
                    HeadPoseResult(
                        orientation=orientation,
                        yaw=yaw,
                        pitch=pitch,
                        roll=roll,
                        confidence=0.90,
                        faces_count=count,
                        backend=self._backend,
                        bbox=(bx, by, bw, bh),
                        is_looking_away=orientation != "forward",
                    )
                )
            return results

        # OpenCV YuNet 5-point landmark path (reuses already-detected faces when provided!)
        det_faces = faces if faces is not None else (
            self._detector.detect(frame, min_confidence=0.45) if self._detector is not None else []
        )
        if not det_faces:
            return []

        count = len(det_faces)
        results = []
        for f in det_faces:
            if f.landmarks is None or f.landmarks.shape != (5, 2):
                continue
            yaw, pitch, roll = estimate_pose_from_yunet_landmarks(f.landmarks)
            orientation = classify_orientation(yaw, pitch, yt, put, pdt)
            results.append(
                HeadPoseResult(
                    orientation=orientation,
                    yaw=yaw,
                    pitch=pitch,
                    roll=roll,
                    confidence=round(float(f.confidence), 4),
                    faces_count=count,
                    backend="opencv_yunet_landmarks",
                    bbox=f.bbox,
                    is_looking_away=orientation != "forward",
                )
            )
        return results
