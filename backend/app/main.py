"""PresentX FastAPI Application Entrypoint."""

from __future__ import annotations

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware

from app.api import academic, attendance, cameras, dashboard_reports, examinations, health_auth, students, timetable
from app.core.config import get_settings
from app.services.ai_service import ai_service
from app.services.scheduler import attendance_scheduler
from app.supabase.client import current_user_jwt

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(name)s: %(message)s")
settings = get_settings()


@asynccontextmanager
async def lifespan(app: FastAPI):
    attendance_scheduler.start()
    yield
    await attendance_scheduler.stop()
    ai_service.shutdown()


app = FastAPI(
    title="PresentX API",
    description="AI-Powered Smart Attendance & Examination Monitoring Backend (ITM Gwalior)",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_origin_regex=settings.cors_origin_regex or None,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.middleware("http")
async def security_headers_middleware(request: Request, call_next):
    response = await call_next(request)
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "DENY")
    response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
    return response


@app.middleware("http")
async def reset_user_jwt_context(request: Request, call_next):
    token = current_user_jwt.set(None)
    try:
        return await call_next(request)
    finally:
        current_user_jwt.reset(token)

API_PREFIX = "/api/v1"
app.include_router(health_auth.router, prefix=API_PREFIX)
app.include_router(academic.router, prefix=API_PREFIX)
app.include_router(students.router, prefix=API_PREFIX)
app.include_router(timetable.router, prefix=API_PREFIX)
app.include_router(attendance.router, prefix=API_PREFIX)
app.include_router(examinations.router, prefix=API_PREFIX)
app.include_router(cameras.router, prefix=API_PREFIX)
app.include_router(dashboard_reports.router, prefix=API_PREFIX)


@app.get("/")
async def root() -> dict[str, str]:
    return {
        "name": "PresentX API",
        "institute": "Institute of Technology & Management, Gwalior",
        "docs": "/docs",
        "health": f"{API_PREFIX}/health",
    }
