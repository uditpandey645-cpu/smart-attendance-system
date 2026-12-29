"""Camera discovery, CRUD, lifecycle, snapshot testing, and classroom assignment."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import Response
from pydantic import BaseModel

from app.core.audit import write_audit_log
from app.core.auth import AuthenticatedUser, require_admin, require_admin_or_faculty
from app.core.config import get_settings
from app.services.ai_service import ai_service
from app.supabase.client import SupabaseError, supabase_client

router = APIRouter(prefix="/cameras", tags=["Camera Management"])


class CameraCreate(BaseModel):
    name: str
    device_index: int | None = None
    stream_url: str | None = None
    source_type: str = "usb"
    classroom: str = "CR 304"
    resolution_width: int = 1280
    resolution_height: int = 720
    target_fps: int = 15
    purpose: str = "both"


@router.get("/discover")
async def discover_hardware_cameras(
    max_index: int = Query(default=6, ge=1, le=12),
    user: AuthenticatedUser = Depends(require_admin_or_faculty),
) -> dict[str, Any]:
    cams = ai_service.list_hardware_cameras(max_index=max_index)
    return {"cameras": cams, "count": len(cams)}


@router.get("")
async def list_cameras(user: AuthenticatedUser = Depends(require_admin_or_faculty)) -> list[dict[str, Any]]:
    try:
        return await supabase_client.select("cameras", order="classroom.asc,name.asc", use_service_role=True)
    except SupabaseError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc


@router.post("")
async def create_camera(body: CameraCreate, user: AuthenticatedUser = Depends(require_admin)) -> dict[str, Any]:
    try:
        row = (await supabase_client.insert("cameras", body.model_dump(), use_service_role=True))[0]
        await write_audit_log(user, "create_camera", "cameras", row["id"], {"name": body.name, "classroom": body.classroom})
        return row
    except SupabaseError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc


@router.patch("/{camera_id}")
async def update_camera(camera_id: str, body: dict[str, Any], user: AuthenticatedUser = Depends(require_admin)) -> dict[str, Any]:
    allowed = {"name", "device_index", "stream_url", "source_type", "classroom", "resolution_width", "resolution_height", "target_fps", "purpose", "is_active"}
    clean = {k: v for k, v in body.items() if k in allowed}
    rows = await supabase_client.update("cameras", {"id": f"eq.{camera_id}"}, clean, use_service_role=True)
    if not rows:
        raise HTTPException(status_code=404, detail="Camera not found")
    await write_audit_log(user, "update_camera", "cameras", camera_id, clean)
    return rows[0]


@router.post("/{camera_id}/start")
async def start_camera(camera_id: str, user: AuthenticatedUser = Depends(require_admin_or_faculty)) -> dict[str, Any]:
    settings = get_settings()
    cams = await supabase_client.select("cameras", filters={"id": f"eq.{camera_id}"}, limit=1, use_service_role=True)
    if not cams:
        raise HTTPException(status_code=404, detail="Camera not found")
    cam = cams[0]
    ok, msg, is_test = ai_service.camera_manager.start_camera(
        camera_id=camera_id,
        device_index=cam.get("device_index"),
        stream_url=cam.get("stream_url"),
        width=int(cam.get("resolution_width") or 1280),
        height=int(cam.get("resolution_height") or 720),
        fps=int(cam.get("target_fps") or 15),
        allow_test_mode=settings.allow_test_mode_when_no_camera,
    )
    status_val = "streaming" if ok else "error"
    await supabase_client.update(
        "cameras",
        {"id": f"eq.{camera_id}"},
        {
            "status": status_val,
            "last_seen_at": datetime.now(timezone.utc).isoformat() if ok else cam.get("last_seen_at"),
            "last_error": None if (ok and not is_test) else msg,
        },
        use_service_role=True,
    )
    return {"ok": ok, "message": msg, "is_test_mode": is_test, "status": status_val}


@router.post("/{camera_id}/stop")
async def stop_camera(camera_id: str, user: AuthenticatedUser = Depends(require_admin_or_faculty)) -> dict[str, Any]:
    ai_service.camera_manager.stop_camera(camera_id)
    await supabase_client.update("cameras", {"id": f"eq.{camera_id}"}, {"status": "offline"}, use_service_role=True)
    return {"ok": True, "status": "offline"}


@router.get("/{camera_id}/snapshot")
async def camera_snapshot(camera_id: str, user: AuthenticatedUser = Depends(require_admin_or_faculty)) -> Response:
    settings = get_settings()
    cams = await supabase_client.select("cameras", filters={"id": f"eq.{camera_id}"}, limit=1, use_service_role=True)
    if not cams:
        raise HTTPException(status_code=404, detail="Camera not found")
    cam = cams[0]
    frame, is_test, err = ai_service.camera_manager.capture_frame(
        camera_id=camera_id,
        device_index=cam.get("device_index"),
        stream_url=cam.get("stream_url"),
        allow_test_mode=settings.allow_test_mode_when_no_camera,
    )
    if frame is None:
        raise HTTPException(status_code=503, detail=err or "Camera frame unavailable")
    jpeg = ai_service.camera_manager.encode_jpeg(frame, quality=82)
    return Response(
        content=jpeg,
        media_type="image/jpeg",
        headers={"X-PresentX-Test-Mode": "true" if is_test else "false"},
    )
