"""Background timetable & automated attendance scheduler.

Runs inside FastAPI lifespan when Supabase service role is configured.
Strictly respects:
  - Asia/Kolkata timezone
  - Lunch break -> no session
  - Saturday NIWD -> no session, no automation
  - Continuous 100-min labs/PBL -> single deduplicated session
"""

from __future__ import annotations

import asyncio
import logging
from datetime import datetime

from app.core.clock import Clock
from app.core.config import get_settings
from app.services.attendance_service import create_or_get_session_for_activity, record_observation
from app.services.timetable_engine import resolve_active_lecture
from app.supabase.client import supabase_client

logger = logging.getLogger(__name__)


class AttendanceScheduler:
    def __init__(self) -> None:
        self._task: asyncio.Task | None = None
        self._stop_event = asyncio.Event()
        self.last_tick_at: str | None = None
        self.last_status: str = "idle"

    def start(self) -> None:
        settings = get_settings()
        if not settings.timetable_scheduler_enabled:
            logger.info("Timetable scheduler disabled via env.")
            return
        if self._task is None or self._task.done():
            self._stop_event.clear()
            self._task = asyncio.create_task(self._run_loop())
            logger.info("PresentX timetable attendance scheduler started.")

    async def stop(self) -> None:
        self._stop_event.set()
        if self._task is not None:
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass
            self._task = None

    async def _run_loop(self) -> None:
        settings = get_settings()
        while not self._stop_event.is_set():
            try:
                await self.tick()
            except Exception as exc:
                logger.warning("Scheduler tick error: %s", exc)
                self.last_status = f"error: {exc}"
            try:
                await asyncio.wait_for(
                    self._stop_event.wait(),
                    timeout=max(5, settings.timetable_poll_interval_seconds),
                )
            except asyncio.TimeoutError:
                continue

    async def tick(self) -> None:
        if not supabase_client.has_service_role:
            self.last_status = "waiting_for_supabase_config"
            return

        settings = get_settings()
        clk = Clock(tz_name=settings.app_timezone)
        now = clk.now()
        self.last_tick_at = now.isoformat()

        # Respect Saturday NIWD globally
        if now.isoweekday() == 6:
            self.last_status = "niwd_saturday"
            return

        timetables = await supabase_client.select(
            "timetable",
            filters={"is_active": "eq.true"},
            use_service_role=True,
        )
        for tt in timetables:
            acts = await supabase_client.select(
                "timetable_activities",
                select="*,faculty(full_name),subjects(code,name)",
                filters={"timetable_id": f"eq.{tt['id']}", "is_active": "eq.true"},
                use_service_role=True,
            )
            for a in acts:
                a["class_section_id"] = tt["class_section_id"]

            res = resolve_active_lecture(
                acts,
                now=now,
                clock=clk,
                default_room=tt.get("default_room") or "CR 304",
                tz_name=tt.get("timezone") or settings.app_timezone,
            )
            if res.status != "in_progress" or not res.attendance_enabled:
                continue

            for act in res.active_activities:
                if not act.get("attendance_enabled"):
                    continue
                session, created = await create_or_get_session_for_activity(
                    act,
                    session_date=now.date(),
                    class_section_id=tt["class_section_id"],
                    auto_created=True,
                    default_room=tt.get("default_room") or "CR 304",
                )
                if created:
                    logger.info("Auto-created attendance session %s for %s", session["id"], act["activity_name"])

                # Trigger scheduled observation if due
                if session["status"] == "active":
                    obs_rows = await supabase_client.select(
                        "attendance_observations",
                        select="observation_number,captured_at",
                        filters={"session_id": f"eq.{session['id']}"},
                        order="observation_number.desc",
                        limit=1,
                        use_service_role=True,
                    )
                    interval_sec = int(session.get("observation_interval_minutes") or 5) * 60
                    expected = int(session.get("expected_observations") or 10)
                    if not obs_rows:
                        # First observation at session start
                        await record_observation(session["id"], observation_number=1)
                    elif obs_rows[0]["observation_number"] < expected:
                        last_at = datetime.fromisoformat(str(obs_rows[0]["captured_at"]).replace("Z", "+00:00"))
                        if (now.astimezone(last_at.tzinfo) - last_at).total_seconds() >= interval_sec:
                            await record_observation(session["id"], observation_number=obs_rows[0]["observation_number"] + 1)

        self.last_status = "ok"


attendance_scheduler = AttendanceScheduler()
