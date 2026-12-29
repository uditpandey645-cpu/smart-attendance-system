"""Application settings loaded strictly from environment variables."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


ROOT_DIR = Path(__file__).resolve().parents[3]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=str(ROOT_DIR / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "PresentX"
    app_env: str = "development"
    app_timezone: str = "Asia/Kolkata"
    backend_host: str = "127.0.0.1"
    backend_port: int = 8000
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173,app://presentx"
    cors_origin_regex: str = ""

    # Supabase (server-side only for service role key)
    supabase_url: str = ""
    supabase_publishable_key: str = ""
    supabase_anon_key: str = ""
    supabase_service_role_key: str = ""
    supabase_jwt_secret: str = ""
    database_url: str = ""

    @property
    def effective_supabase_public_key(self) -> str:
        """Return publishable key (preferred) or legacy anon key."""
        for candidate in (self.supabase_publishable_key, self.supabase_anon_key):
            if candidate and not candidate.startswith("YOUR_SUPABASE_"):
                return candidate
        return ""

    # Security & Biometric Encryption
    biometric_encryption_key: str = ""
    initial_admin_setup_token: str = ""

    # AI Engine
    face_recognition_backend: str = "auto"
    face_similarity_threshold: float = 0.45
    face_detection_min_confidence: float = 0.60
    min_face_size_px: int = 48
    min_blur_variance: float = 60.0
    head_pose_yaw_threshold: float = 28.0
    head_pose_pitch_up_threshold: float = 22.0
    head_pose_pitch_down_threshold: float = 22.0
    head_pose_sustained_seconds: float = 4.0
    head_pose_alert_cooldown_seconds: float = 30.0
    ai_models_dir: str = str(ROOT_DIR / "models")
    local_data_dir: str = str(ROOT_DIR / "local_data")
    enable_exam_video_recording: bool = False

    # Attendance scheduler
    timetable_scheduler_enabled: bool = True
    timetable_poll_interval_seconds: int = 15
    default_observation_interval_minutes: int = 5
    default_attendance_threshold_percent: float = 75.0
    continuous_lab_split_policy: str = "single_session"

    # Camera defaults
    default_camera_width: int = 1280
    default_camera_height: int = 720
    default_camera_fps: int = 15
    allow_test_mode_when_no_camera: bool = True

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    @property
    def supabase_configured(self) -> bool:
        return bool(
            self.supabase_url
            and "YOUR_PROJECT_REF" not in self.supabase_url
            and self.effective_supabase_public_key
        )

    @property
    def supabase_admin_configured(self) -> bool:
        return bool(
            self.supabase_configured
            and self.supabase_service_role_key
            and not self.supabase_service_role_key.startswith("YOUR_SUPABASE_")
        )


@lru_cache
def get_settings() -> Settings:
    return Settings()
