"""Intelligent examination monitoring state machine.

Handles:
  - Temporal smoothing (ignores brief natural glances)
  - Looking Left / Right / Down / Up sustained alerts
  - Looking Away (combined prolonged non-forward gaze)
  - Frequent Head Movement (repeated direction switches within a short window)
  - Mobile Phone Detected (HIGH severity from real YOLOv8n detector)
  - Face Not Visible (student leaves frame)
  - Multiple Faces Detected (more than 1 person in frame)
  - Camera Interrupted notification support

IMPORTANT POLICY:
  Generated alerts are neutral indicators for human faculty review ONLY.
  They are NOT proof of cheating and never automatically accuse students.
  Continuous examination video is NOT saved by default.
"""

from __future__ import annotations

import time
from collections import deque
from dataclasses import dataclass, field


ORIENTATION_TO_CATEGORY = {
    "left": "sustained_left_orientation",
    "right": "sustained_right_orientation",
    "up": "sustained_upward_orientation",
    "down": "sustained_downward_orientation",
    "face_not_visible": "face_not_visible",
}

CATEGORY_DEFAULT_SEVERITY = {
    "sustained_left_orientation": "low",
    "sustained_right_orientation": "low",
    "sustained_upward_orientation": "low",
    "sustained_downward_orientation": "medium",
    "looking_away": "medium",
    "frequent_head_movement": "medium",
    "face_not_visible": "medium",
    "multiple_faces_detected": "high",
    "mobile_phone_detected": "high",
    "camera_interrupted": "high",
    "low_camera_quality": "low",
}


@dataclass
class PendingAlert:
    subject_key: str
    alert_category: str
    orientation: str
    yaw: float
    pitch: float
    roll: float
    duration_seconds: float
    confidence: float
    severity: str
    occurred_at: float
    object_label: str | None = None
    bbox: tuple[int, int, int, int] | None = None


@dataclass
class SubjectTrackState:
    recent_orientations: deque[tuple[float, str]] = field(default_factory=lambda: deque(maxlen=60))
    direction_switches: deque[float] = field(default_factory=lambda: deque(maxlen=40))
    last_orientation: str = "forward"
    sustained_label: str | None = None
    sustained_since: float | None = None
    non_forward_since: float | None = None
    repeat_counts: dict[str, int] = field(default_factory=dict)
    last_alert_at: dict[str, float] = field(default_factory=dict)


class ExaminationMonitorState:
    """Applies temporal smoothing, sustained-duration thresholds, movement frequency & cooldowns."""

    def __init__(
        self,
        sustained_seconds: float = 2.0,
        face_missing_seconds: float = 2.5,
        cooldown_seconds: float = 12.0,
        smoothing_window_seconds: float = 1.2,
        frequent_movement_switches: int = 4,
        frequent_movement_window_seconds: float = 15.0,
    ) -> None:
        self.sustained_seconds = sustained_seconds
        self.face_missing_seconds = face_missing_seconds
        self.cooldown_seconds = cooldown_seconds
        self.smoothing_window_seconds = smoothing_window_seconds
        self.frequent_movement_switches = frequent_movement_switches
        self.frequent_movement_window_seconds = frequent_movement_window_seconds
        self._tracks: dict[str, SubjectTrackState] = {}
        self.total_switches_recent = 0

    def _get_track(self, key: str) -> SubjectTrackState:
        if key not in self._tracks:
            self._tracks[key] = SubjectTrackState()
        return self._tracks[key]

    def _smoothed_orientation(self, track: SubjectTrackState, now: float) -> str:
        cutoff = now - self.smoothing_window_seconds
        while track.recent_orientations and track.recent_orientations[0][0] < cutoff:
            track.recent_orientations.popleft()
        if not track.recent_orientations:
            return "forward"
        counts: dict[str, int] = {}
        last_seen: dict[str, float] = {}
        for ts, label in track.recent_orientations:
            counts[label] = counts.get(label, 0) + 1
            last_seen[label] = ts
        # Break ties in favor of the most recent orientation (prevents stale false alerts)
        return max(counts.keys(), key=lambda lbl: (counts[lbl], last_seen[lbl]))

    def _can_fire(self, track: SubjectTrackState, category: str, ts: float, cooldown: float | None = None) -> bool:
        cd = self.cooldown_seconds if cooldown is None else cooldown
        last = track.last_alert_at.get(category)
        if last is None or (ts - last) >= cd:
            track.last_alert_at[category] = ts
            track.repeat_counts[category] = track.repeat_counts.get(category, 0) + 1
            return True
        return False

    def _severity_for(self, track: SubjectTrackState, category: str) -> str:
        base = CATEGORY_DEFAULT_SEVERITY.get(category, "low")
        # Escalate repeated low alerts to medium automatically
        if base == "low" and track.repeat_counts.get(category, 0) >= 2:
            return "medium"
        return base

    def record_phone_detection(
        self,
        subject_key: str,
        confidence: float,
        bbox: tuple[int, int, int, int] | None,
        now: float | None = None,
    ) -> list[PendingAlert]:
        ts = time.time() if now is None else now
        track = self._get_track(subject_key)
        if self._can_fire(track, "mobile_phone_detected", ts, cooldown=max(6.0, self.cooldown_seconds * 0.7)):
            return [
                PendingAlert(
                    subject_key=subject_key,
                    alert_category="mobile_phone_detected",
                    orientation="phone_detected",
                    yaw=0.0,
                    pitch=0.0,
                    roll=0.0,
                    duration_seconds=0.0,
                    confidence=round(float(confidence), 4),
                    severity="high",
                    occurred_at=ts,
                    object_label="cell phone",
                    bbox=bbox,
                )
            ]
        return []

    def update(
        self,
        subject_key: str,
        orientation: str,
        yaw: float,
        pitch: float,
        roll: float,
        confidence: float,
        faces_count: int,
        now: float | None = None,
        person_count: int = 0,
    ) -> list[PendingAlert]:
        ts = time.time() if now is None else now
        track = self._get_track(subject_key)
        alerts: list[PendingAlert] = []

        # 1. Multiple faces / people detected (HIGH severity)
        if faces_count > 1 or person_count > 1:
            if self._can_fire(track, "multiple_faces_detected", ts):
                alerts.append(
                    PendingAlert(
                        subject_key=subject_key,
                        alert_category="multiple_faces_detected",
                        orientation=orientation,
                        yaw=yaw,
                        pitch=pitch,
                        roll=roll,
                        duration_seconds=0.0,
                        confidence=round(float(confidence), 4),
                        severity="high",
                        occurred_at=ts,
                    )
                )

        # 2. Track direction changes for Frequent Head Movement detection
        if orientation in ("left", "right", "down", "up") and orientation != track.last_orientation:
            track.direction_switches.append(ts)
        track.last_orientation = orientation

        sw_cutoff = ts - self.frequent_movement_window_seconds
        while track.direction_switches and track.direction_switches[0] < sw_cutoff:
            track.direction_switches.popleft()
        self.total_switches_recent = len(track.direction_switches)

        if len(track.direction_switches) >= self.frequent_movement_switches:
            if self._can_fire(track, "frequent_head_movement", ts, cooldown=max(12.0, self.cooldown_seconds)):
                alerts.append(
                    PendingAlert(
                        subject_key=subject_key,
                        alert_category="frequent_head_movement",
                        orientation=orientation,
                        yaw=yaw,
                        pitch=pitch,
                        roll=roll,
                        duration_seconds=round(self.frequent_movement_window_seconds, 1),
                        confidence=round(float(confidence), 4),
                        severity="medium",
                        occurred_at=ts,
                    )
                )

        # 3. Temporal smoothing for sustained head orientation & face missing
        if track.recent_orientations and (ts - track.recent_orientations[-1][0]) > max(self.smoothing_window_seconds * 2.0, 3.0):
            # Long pause between observations: reset sustained timer cleanly
            track.sustained_label = None
            track.sustained_since = None
            track.non_forward_since = None
            track.recent_orientations.clear()
        track.recent_orientations.append((ts, orientation))
        smoothed = self._smoothed_orientation(track, ts)

        if smoothed == "forward":
            track.sustained_label = None
            track.sustained_since = None
            track.non_forward_since = None
            return alerts

        if track.non_forward_since is None:
            track.non_forward_since = ts

        if track.sustained_label != smoothed:
            track.sustained_label = smoothed
            track.sustained_since = ts
            return alerts

        if track.sustained_since is None:
            track.sustained_since = ts
            return alerts

        duration = ts - track.sustained_since
        needed = self.face_missing_seconds if smoothed == "face_not_visible" else self.sustained_seconds
        category = ORIENTATION_TO_CATEGORY.get(smoothed)

        if category and duration >= needed:
            if self._can_fire(track, category, ts):
                alerts.append(
                    PendingAlert(
                        subject_key=subject_key,
                        alert_category=category,
                        orientation=smoothed,
                        yaw=yaw,
                        pitch=pitch,
                        roll=roll,
                        duration_seconds=round(duration, 2),
                        confidence=round(float(confidence), 4),
                        severity=self._severity_for(track, category),
                        occurred_at=ts,
                    )
                )

        # 4. Combined prolonged looking away across non-forward directions
        if smoothed != "face_not_visible" and track.non_forward_since is not None:
            away_dur = ts - track.non_forward_since
            if away_dur >= max(self.sustained_seconds * 2.2, 5.0):
                if self._can_fire(track, "looking_away", ts, cooldown=max(15.0, self.cooldown_seconds * 1.2)):
                    alerts.append(
                        PendingAlert(
                            subject_key=subject_key,
                            alert_category="looking_away",
                            orientation=smoothed,
                            yaw=yaw,
                            pitch=pitch,
                            roll=roll,
                            duration_seconds=round(away_dur, 2),
                            confidence=round(float(confidence), 4),
                            severity="medium",
                            occurred_at=ts,
                        )
                    )

        return alerts
