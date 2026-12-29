"""Image quality checks for classroom and examination frames."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Tuple

import cv2
import numpy as np


@dataclass
class QualityMetrics:
    width: int
    height: int
    blur_variance: float
    brightness: float
    contrast: float
    quality_score: float
    is_acceptable: bool
    issues: list[str]


def evaluate_image_quality(
    frame: np.ndarray | None,
    min_blur_variance: float = 60.0,
    min_brightness: float = 35.0,
    max_brightness: float = 235.0,
    min_resolution: Tuple[int, int] = (320, 240),
) -> QualityMetrics:
    """Assess sharpness (Laplacian variance), brightness, and contrast."""
    if frame is None or frame.size == 0:
        return QualityMetrics(
            width=0,
            height=0,
            blur_variance=0.0,
            brightness=0.0,
            contrast=0.0,
            quality_score=0.0,
            is_acceptable=False,
            issues=["empty_frame"],
        )

    h, w = frame.shape[:2]
    gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY) if frame.ndim == 3 else frame
    blur_var = float(cv2.Laplacian(gray, cv2.CV_64F).var())
    brightness = float(np.mean(gray))
    contrast = float(np.std(gray))

    issues: list[str] = []
    if w < min_resolution[0] or h < min_resolution[1]:
        issues.append("low_resolution")
    if blur_var < min_blur_variance:
        issues.append("blurry_image")
    if brightness < min_brightness:
        issues.append("too_dark")
    elif brightness > max_brightness:
        issues.append("overexposed")
    if contrast < 15.0:
        issues.append("low_contrast")

    blur_score = min(1.0, blur_var / max(min_blur_variance * 2.5, 1.0))
    bright_penalty = 0.0
    if brightness < min_brightness:
        bright_penalty = (min_brightness - brightness) / max(min_brightness, 1.0)
    elif brightness > max_brightness:
        bright_penalty = (brightness - max_brightness) / max(255.0 - max_brightness, 1.0)
    contrast_score = min(1.0, contrast / 55.0)
    score = max(0.0, min(1.0, 0.45 * blur_score + 0.35 * (1.0 - bright_penalty) + 0.20 * contrast_score))

    return QualityMetrics(
        width=w,
        height=h,
        blur_variance=round(blur_var, 2),
        brightness=round(brightness, 2),
        contrast=round(contrast, 2),
        quality_score=round(score, 4),
        is_acceptable=len(issues) == 0,
        issues=issues,
    )


def crop_face(
    frame: np.ndarray,
    bbox: tuple[int, int, int, int],
    margin_ratio: float = 0.15,
) -> np.ndarray:
    """Safely crop a face region (x, y, w, h) with optional padding."""
    h, w = frame.shape[:2]
    x, y, bw, bh = bbox
    pad_x = int(bw * margin_ratio)
    pad_y = int(bh * margin_ratio)
    x1 = max(0, x - pad_x)
    y1 = max(0, y - pad_y)
    x2 = min(w, x + bw + pad_x)
    y2 = min(h, y + bh + pad_y)
    if x2 <= x1 or y2 <= y1:
        return frame
    return frame[y1:y2, x1:x2]
