# PresentX — AI-Powered Smart Attendance & Examination Monitoring System

**Institute of Technology & Management, Gwalior**  
Department of CSE • Branch: CS • 3rd Semester • Batch D • Academic Session: July–December 2026  
Default Classroom: `CR 304` • Official Timetable Effective Date: `07 September 2026` • Timezone: `Asia/Kolkata`

---

## Architecture Overview

```text
PRESENTX = React 19 + TypeScript + Electron + FastAPI + Python AI Engine + Supabase (PostgreSQL, Auth, Storage, Realtime, RLS)
```

| Layer | Directory | Technologies |
|---|---|---|
| Desktop Frontend | `desktop/` | React 19, TypeScript, Vite, Tailwind CSS, Lucide React, Recharts, React Router, Zustand, Electron, Electron Builder |
| Backend API & Scheduler | `backend/` | FastAPI, Pydantic, httpx Supabase client, Asia/Kolkata timetable engine, background attendance scheduler |
| AI & Computer Vision | `ai_engine/` | OpenCV, MediaPipe Face Mesh, NumPy, Fernet encryption, modular face detection (YuNet/MediaPipe/Haar) & recognition (InsightFace/FaceNet/SFace) |
| Cloud Database & Security | `supabase/` | PostgreSQL migrations, Row Level Security (RLS), Private Storage buckets, Realtime publication, idempotent official timetable seed, Edge Function |

---

## Quick Start (Windows PowerShell)

### 1. Configure Environment Variables

```powershell
Copy-Item .env.example .env
Copy-Item desktop\.env.example desktop\.env
```

Generate a Fernet biometric encryption key (backend `.env` **only**):

```powershell
python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
```

Fill in `.env` with your Supabase Project URL, Anon Key, Service Role Key, and generated `BIOMETRIC_ENCRYPTION_KEY`.  
Fill in `desktop/.env` with **ONLY** `VITE_SUPABASE_URL` and `VITE_SUPABASE_ANON_KEY` (never add server keys to `desktop/.env`!).

### 2. Initialize Supabase Database

Run the following SQL files in order inside your Supabase Dashboard **SQL Editor** (or via Supabase CLI):

1. `supabase/migrations/20260907000001_initial_schema.sql`
2. `supabase/migrations/20260907000002_rls_and_storage.sql`
3. `supabase/migrations/20260907000003_realtime_and_functions.sql`
4. `supabase/seed.sql` (idempotent — safe to re-run without duplicating rows or deleting students/attendance)

### 3. Provision Initial Administrator (No Hardcoded Passwords)

```powershell
cd backend
python scripts\provision_admin.py --email uditpandey645@gmail.com --name "PresentX Admin"
```

### 4. Download Face Detection & Recognition Models (Optional / Recommended)

Downloads open-licensed OpenCV YuNet + SFace ONNX weights into `models/`:

```powershell
python backend\scripts\download_models.py
```

### 5. Install Python Dependencies & Start FastAPI Backend

```powershell
pip install -r backend\requirements.txt
Set-Location backend
uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
```

Interactive OpenAPI docs: `http://127.0.0.1:8000/docs`

### 6. Install Desktop Dependencies & Run Frontend / Electron

```powershell
Set-Location desktop
npm install
npm run dev
```

In a second PowerShell terminal to run inside Electron:

```powershell
Set-Location desktop
$env:VITE_DEV_SERVER_URL="http://localhost:5173"
npm run electron:dev
```

### 7. Production Desktop Build

```powershell
Set-Location desktop
npm run electron:build
```

Produces the Windows installer (`.exe`) and portable build inside `desktop/release/`.

---

## Automated Tests

```powershell
python -m pytest backend\tests\ -v
```

See [TESTING_REPORT.md](TESTING_REPORT.md) for verified execution results.

---

## AI Examination Monitoring Architecture

| Detection Engine | Model / Library | What It Detects |
|---|---|---|
| Face & 5-Point Landmarks | OpenCV YuNet (`models/face_detection_yunet_2023mar.onnx`) | Multi-face detection, bounding boxes, eye/nose/mouth landmarks (reused once per frame) |
| Face Recognition | OpenCV SFace (`models/face_recognition_sface_2021dec.onnx`) | 128-D normalized deep face embeddings (Fernet-encrypted in private Supabase Storage) |
| Head-Pose & Gaze | `ai_engine/head_pose/estimator.py` (YuNet 5-point geometry; MediaPipe Face Mesh when installed) | Yaw/Pitch/Roll, Looking Left/Right/Down/Up, Looking Away, Face Missing, Multiple Faces |
| Mobile Phone Detection | YOLOv8n ONNX Runtime (`models/yolov8n.onnx`) | Real COCO class `67` (`cell phone`) & class `0` (`person`) with NMS and student-proximity tagging |
| Intelligent Alert State | `ai_engine/examination/monitor.py` | Temporal smoothing, configurable sustained durations, rolling direction-switch counter (`frequent_head_movement`), cooldowns, automatic severity escalation (`low` → `medium` → `high`) |

- **Privacy:** Continuous examination video is **never** recorded by default. Optional single-frame JPEG evidence snapshots are uploaded **only when a Medium/High alert triggers** to the private Supabase bucket `examination-evidence`.
- **Dashboard Performance:** Route-level `React.lazy` code splitting + skeleton loaders, in-memory SWR `GET` caching with automatic mutation invalidation, request deduplication, short-TTL server JWT caching, and parallel `asyncio.gather()` Supabase queries.

---

## Documentation Index

- [ARCHITECTURE.md](ARCHITECTURE.md)
- [DATABASE_SCHEMA.md](DATABASE_SCHEMA.md)
- [SUPABASE_SETUP.md](SUPABASE_SETUP.md)
- [AI_ENGINE_DOCUMENTATION.md](AI_ENGINE_DOCUMENTATION.md)
- [CAMERA_SETUP.md](CAMERA_SETUP.md)
- [TIMETABLE_CONFIGURATION.md](TIMETABLE_CONFIGURATION.md)
- [ATTENDANCE_ENGINE.md](ATTENDANCE_ENGINE.md)
- [API_DOCUMENTATION.md](API_DOCUMENTATION.md)
- [TESTING_REPORT.md](TESTING_REPORT.md)
