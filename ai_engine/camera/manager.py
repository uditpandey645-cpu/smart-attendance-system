"""Camera hardware discovery and resilient capture management."""

from __future__ import annotations

import logging
import threading
import time
from dataclasses import dataclass, field
from typing import Any

import cv2
import numpy as np

logger = logging.getLogger(__name__)


@dataclass
class DetectedCamera:
    device_index: int
    name: str
    width: int
    height: int
    fps: float
    backend: str
    available: bool = True


@dataclass
class CameraSessionState:
    camera_id: str
    device_index: int | None
    stream_url: str | None
    width: int
    height: int
    fps: int
    is_running: bool = False
    is_test_mode: bool = False
    last_error: str | None = None
    last_frame_at: float | None = None
    capture: Any = field(default=None, repr=False)
    lock: threading.Lock = field(default_factory=threading.Lock, repr=False)


def discover_cameras(max_index: int = 6) -> list[DetectedCamera]:
    """Probe available local cameras without assuming index 0 exists."""
    found: list[DetectedCamera] = []
    api_preference = cv2.CAP_DSHOW if hasattr(cv2, "CAP_DSHOW") else cv2.CAP_ANY
    backend_name = "DSHOW" if api_preference == getattr(cv2, "CAP_DSHOW", -1) else "ANY"

    for idx in range(max_index):
        cap = None
        try:
            cap = cv2.VideoCapture(idx, api_preference)
            if cap is not None and cap.isOpened():
                width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH) or 640)
                height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT) or 480)
                fps = float(cap.get(cv2.CAP_PROP_FPS) or 15.0)
                found.append(
                    DetectedCamera(
                        device_index=idx,
                        name=f"Camera Device #{idx}",
                        width=width,
                        height=height,
                        fps=fps if fps > 0 else 15.0,
                        backend=backend_name,
                        available=True,
                    )
                )
        except Exception as exc:
            logger.debug("Camera probe failed at index %s: %s", idx, exc)
        finally:
            if cap is not None:
                cap.release()
    return found


def make_test_pattern_frame(width: int = 640, height: int = 360, label: str = "NO CAMERA - TEST MODE") -> np.ndarray:
    """Create an explicitly labeled test-mode frame when hardware is unavailable."""
    frame = np.zeros((height, width, 3), dtype=np.uint8)
    frame[:, :] = (28, 34, 48)
    cv2.rectangle(frame, (12, 12), (width - 12, height - 12), (80, 120, 200), 2)
    cv2.putText(frame, "PRESENTX TEST MODE", (32, 68), cv2.FONT_HERSHEY_SIMPLEX, 0.9, (240, 245, 255), 2)
    cv2.putText(frame, label, (32, 110), cv2.FONT_HERSHEY_SIMPLEX, 0.65, (120, 180, 255), 1)
    cv2.putText(
        frame,
        "No physical camera connected. Connect a USB/RTSP camera for live AI.",
        (32, 152),
        cv2.FONT_HERSHEY_SIMPLEX,
        0.48,
        (180, 192, 210),
        1,
    )
    ts = time.strftime("%Y-%m-%d %H:%M:%S")
    cv2.putText(frame, f"Timestamp: {ts}", (32, height - 32), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (160, 215, 175), 1)
    return frame


class CameraManager:
    """Manages active camera handles safely across threads."""

    def __init__(self) -> None:
        self._sessions: dict[str, CameraSessionState] = {}
        self._global_lock = threading.Lock()

    def start_camera(
        self,
        camera_id: str,
        device_index: int | None = None,
        stream_url: str | None = None,
        width: int = 1280,
        height: int = 720,
        fps: int = 15,
        allow_test_mode: bool = False,
    ) -> tuple[bool, str, bool]:
        """Open a camera source. Returns (ok, message, is_test_mode)."""
        with self._global_lock:
            existing = self._sessions.get(camera_id)
            if existing and existing.is_running:
                return True, "Camera already running", existing.is_test_mode

            source: int | str | None = stream_url if stream_url else device_index
            cap = None
            last_error: str | None = None
            if source is not None:
                try:
                    if isinstance(source, int) and hasattr(cv2, "CAP_DSHOW"):
                        cap = cv2.VideoCapture(source, cv2.CAP_DSHOW)
                    else:
                        cap = cv2.VideoCapture(source)
                    if cap is not None and cap.isOpened():
                        cap.set(cv2.CAP_PROP_FRAME_WIDTH, width)
                        cap.set(cv2.CAP_PROP_FRAME_HEIGHT, height)
                        cap.set(cv2.CAP_PROP_FPS, fps)
                    else:
                        if cap is not None:
                            cap.release()
                        cap = None
                        last_error = f"Unable to open camera source {source!r}"
                except Exception as exc:
                    cap = None
                    last_error = str(exc)
            else:
                last_error = "No device index or stream URL configured"

            if cap is None:
                if allow_test_mode:
                    state = CameraSessionState(
                        camera_id=camera_id,
                        device_index=device_index,
                        stream_url=stream_url,
                        width=width,
                        height=height,
                        fps=fps,
                        is_running=True,
                        is_test_mode=True,
                        last_error=last_error,
                    )
                    self._sessions[camera_id] = state
                    return True, f"Started in TEST MODE ({last_error})", True
                return False, last_error or "Camera unavailable", False

            state = CameraSessionState(
                camera_id=camera_id,
                device_index=device_index,
                stream_url=stream_url,
                width=int(cap.get(cv2.CAP_PROP_FRAME_WIDTH) or width),
                height=int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT) or height),
                fps=int(cap.get(cv2.CAP_PROP_FPS) or fps),
                is_running=True,
                is_test_mode=False,
                capture=cap,
            )
            self._sessions[camera_id] = state
            return True, "Camera streaming started", False

    def stop_camera(self, camera_id: str) -> bool:
        with self._global_lock:
            state = self._sessions.pop(camera_id, None)
        if state is None:
            return False
        with state.lock:
            state.is_running = False
            if state.capture is not None:
                try:
                    state.capture.release()
                except Exception:
                    pass
                state.capture = None
        return True

    def capture_frame(
        self,
        camera_id: str,
        device_index: int | None = None,
        stream_url: str | None = None,
        allow_test_mode: bool = False,
    ) -> tuple[np.ndarray | None, bool, str | None]:
        """Return (frame, is_test_mode, error_message)."""
        state = self._sessions.get(camera_id)
        if state is None:
            ok, msg, is_test = self.start_camera(
                camera_id=camera_id,
                device_index=device_index,
                stream_url=stream_url,
                allow_test_mode=allow_test_mode,
            )
            if not ok:
                return None, False, msg
            state = self._sessions.get(camera_id)
            if state is None:
                return None, False, "Camera session disappeared"

        with state.lock:
            if state.is_test_mode:
                state.last_frame_at = time.time()
                return make_test_pattern_frame(label=f"CAMERA {camera_id[:8]} - TEST MODE"), True, state.last_error

            if state.capture is None or not state.capture.isOpened():
                state.last_error = "Camera disconnected"
                if allow_test_mode:
                    return make_test_pattern_frame(label="CAMERA DISCONNECTED - TEST MODE"), True, state.last_error
                return None, False, state.last_error

            ok, frame = state.capture.read()
            if not ok or frame is None:
                state.last_error = "Failed to read frame from camera"
                return None, False, state.last_error
            state.last_frame_at = time.time()
            state.last_error = None
            return frame, False, None

    def encode_jpeg(self, frame: np.ndarray, quality: int = 80) -> bytes:
        ok, buf = cv2.imencode(".jpg", frame, [int(cv2.IMWRITE_JPEG_QUALITY), quality])
        if not ok:
            raise RuntimeError("Failed to encode frame as JPEG")
        return bytes(buf.tobytes())

    def stop_all(self) -> None:
        for cid in list(self._sessions.keys()):
            self.stop_camera(cid)
