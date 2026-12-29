"""Attendance calculation rules decoupled from HTTP/database layers."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass
class StudentAttendanceSummary:
    student_id: str
    successful_observations: int
    failed_observations: int
    valid_observations: int
    attendance_percentage: float
    status: str  # present | absent | pending


def calculate_student_attendance(
    student_id: str,
    successful_observations: int,
    valid_observations: int,
    expected_observations: int,
    threshold_percent: float = 75.0,
    is_finalized: bool = False,
) -> StudentAttendanceSummary:
    """Compute attendance percentage & status without penalizing missing frames prematurely."""
    valid = max(0, int(valid_observations))
    succ = max(0, min(int(successful_observations), valid)) if valid > 0 else 0
    failed = max(0, valid - succ)
    pct = round((succ / valid) * 100.0, 2) if valid > 0 else 0.0

    if not is_finalized:
        if valid == 0:
            status = "pending"
        elif pct >= threshold_percent:
            status = "present"
        else:
            # While session is still in progress, avoid marking absent based on a single missed frame
            status = "pending"
    else:
        status = "present" if (valid > 0 and pct >= threshold_percent) else "absent"

    return StudentAttendanceSummary(
        student_id=student_id,
        successful_observations=succ,
        failed_observations=failed,
        valid_observations=valid,
        attendance_percentage=pct,
        status=status,
    )
