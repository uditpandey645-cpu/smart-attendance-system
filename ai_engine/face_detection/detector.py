"""Modular multi-face detector supporting YuNet (ONNX), MediaPipe, and OpenCV Haar."""

from __future__ import annotations

import logging
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import cv2
import numpy as np

logger = logging.getLogger(__name__)


@dataclass
class DetectedFace:
    bbox: tuple[int, int, int, int]  # x, y, w, h
    confidence: float
    landmarks: np.ndarray | None = None  # optional 5-point landmarks for YuNet alignment
    detector: str = "unknown"


class MultiFaceDetector:
    """Detects multiple faces in classroom frames using the strongest available backend."""

    def __init__(
        self,
        models_dir: str | Path = "./models",
        min_confidence: float = 0.60,
        min_face_size_px: int = 48,
    ) -> None:
        self.models_dir = Path(models_dir)
        self.min_confidence = min_confidence
        self.min_face_size_px = min_face_size_px
        self._backend_name = "none"
        self._yunet: Any = None
        self._mp_detector: Any = None
        self._haar: Any = None
        self._init_backend()

    @property
    def backend_name(self) -> str:
        return self._backend_name

    def _init_backend(self) -> None:
        # 1. Preferred: OpenCV YuNet ONNX (accurate, multi-face, fast, emits 5 landmarks)
        yunet_path = self.models_dir / "face_detection_yunet_2023mar.onnx"
        if yunet_path.exists() and hasattr(cv2, "FaceDetectorYN"):
            try:
                self._yunet = cv2.FaceDetectorYN.create(
                    str(yunet_path),
                    "",
                    (640, 480),
                    score_threshold=self.min_confidence,
                    nms_threshold=0.3,
                    top_k=5000,
                )
                self._backend_name = "opencv_yunet"
                return
            except Exception as exc:
                logger.warning("Failed to initialize YuNet detector: %s", exc)

        # 2. Optional: MediaPipe Face Detection (if installed)
        try:
            import mediapipe as mp  # type: ignore

            if hasattr(mp, "solutions") and hasattr(mp.solutions, "face_detection"):
                self._mp_detector = mp.solutions.face_detection.FaceDetection(
                    model_selection=1,
                    min_detection_confidence=self.min_confidence,
                )
                self._backend_name = "mediapipe_face_detection"
                return
        except Exception:
            pass

        # 3. Built-in fallback: OpenCV Haar Cascade (when available in OpenCV 4.x)
        if hasattr(cv2, "CascadeClassifier") and hasattr(cv2, "data") and hasattr(cv2.data, "haarcascades"):
            cascade_path = Path(cv2.data.haarcascades) / "haarcascade_frontalface_default.xml"
            if cascade_path.exists():
                clf = cv2.CascadeClassifier(str(cascade_path))
                if not clf.empty():
                    self._haar = clf
                    self._backend_name = "opencv_haar"
                    return

        self._backend_name = "unavailable"

    def detect(self, frame: np.ndarray, min_confidence: float | None = None) -> list[DetectedFace]:
        if frame is None or frame.size == 0:
            return []
        cutoff = self.min_confidence if min_confidence is None else min_confidence
        h, w = frame.shape[:2]
        results: list[DetectedFace] = []

        if self._backend_name == "opencv_yunet" and self._yunet is not None:
            self._yunet.setInputSize((w, h))
            if hasattr(self._yunet, "setScoreThreshold"):
                self._yunet.setScoreThreshold(float(cutoff))
            _, faces = self._yunet.detect(frame)
            if faces is not None:
                for row in faces:
                    x, y, bw, bh = int(row[0]), int(row[1]), int(row[2]), int(row[3])
                    conf = float(row[14])
                    if conf < cutoff or bw < self.min_face_size_px or bh < self.min_face_size_px:
                        continue
                    landmarks = row[4:14].reshape(5, 2).astype(np.float32)
                    results.append(
                        DetectedFace(
                            bbox=(max(0, x), max(0, y), max(0, bw), max(0, bh)),
                            confidence=round(conf, 4),
                            landmarks=landmarks,
                            detector="opencv_yunet",
                        )
                    )
            return results

        if self._backend_name == "mediapipe_face_detection" and self._mp_detector is not None:
            rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
            out = self._mp_detector.process(rgb)
            if out and out.detections:
                for det in out.detections:
                    conf = float(det.score[0]) if det.score else 0.0
                    box = det.location_data.relative_bounding_box
                    x = max(0, int(box.xmin * w))
                    y = max(0, int(box.ymin * h))
                    bw = max(0, int(box.width * w))
                    bh = max(0, int(box.height * h))
                    if conf < self.min_confidence or bw < self.min_face_size_px or bh < self.min_face_size_px:
                        continue
                    results.append(
                        DetectedFace(
                            bbox=(x, y, bw, bh),
                            confidence=round(conf, 4),
                            detector="mediapipe_face_detection",
                        )
                    )
            return results

        if self._backend_name == "opencv_haar" and self._haar is not None:
            gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY) if frame.ndim == 3 else frame
            gray = cv2.equalizeHist(gray)
            rects = self._haar.detectMultiScale(
                gray,
                scaleFactor=1.1,
                minNeighbors=5,
                minSize=(self.min_face_size_px, self.min_face_size_px),
            )
            for (x, y, bw, bh) in rects:
                results.append(
                    DetectedFace(
                        bbox=(int(x), int(y), int(bw), int(bh)),
                        confidence=0.70,  # Haar does not output calibrated probability
                        detector="opencv_haar",
                    )
                )
            return results

        return results
