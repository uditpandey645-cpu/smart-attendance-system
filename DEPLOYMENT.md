# PresentX Production Deployment Guide

## Production Architecture

```text
Browser / Users
   │
   ▼
Vercel (React 19 + TypeScript + Vite SPA in `desktop/`)
   │  ├── Auth / Realtime ───────────────► Supabase Cloud (PostgreSQL, Auth, Storage, Realtime)
   │  └── HTTPS API + Frame Uploads ─────► External Python Container (FastAPI + `ai_engine/`)
                                             ├── OpenCV YuNet + SFace (auto-downloaded in Docker build)
                                             ├── YOLOv8n ONNX Runtime (optional phone detection model)
                                             ├── Fernet Biometric Encryption (server-side only)
                                             ├── Persistent Timetable Attendance Scheduler
                                             └── Supabase Service-Role Storage & DB Client
```

### Why the Backend Is Hosted Externally (Not Vercel Serverless)

The FastAPI backend (`backend/` + `ai_engine/`) cannot run reliably on Vercel Serverless Functions because it relies on:
- Native Python CV/ML packages (`opencv-python-headless`, `numpy`, `onnxruntime`, `Pillow`) and ONNX model weights (`~52 MB`).
- An always-on background `asyncio` task (`AttendanceScheduler`) started inside FastAPI `lifespan`.
- Stateful in-memory examination tracking (`ExaminationMonitorState`, `_SESSION_CACHE`) and optional hardware/RTSP camera handles.

---

## 1. Deploy the Backend Container (Render / Railway / Fly.io / VPS)

A production `Dockerfile`, `.dockerignore`, `backend/requirements-prod.txt`, and `render.yaml` blueprint are included at the repository root.

### Required Backend Environment Variables

| Variable | Required | Description |
|---|---|---|
| `APP_ENV` | Yes | Set to `production` |
| `APP_TIMEZONE` | Yes | `Asia/Kolkata` |
| `CORS_ORIGINS` | Yes | Comma-separated origins including your Vercel URL, e.g. `https://your-app.vercel.app` |
| `CORS_ORIGIN_REGEX` | Optional | Regex for Vercel preview URLs if desired |
| `SUPABASE_URL` | Yes | Your Supabase project URL |
| `SUPABASE_PUBLISHABLE_KEY` | Yes | Your Supabase publishable/anon key |
| `SUPABASE_SERVICE_ROLE_KEY` | **Yes** | **Server-side only.** Required for storage uploads (photos, encrypted embeddings, exam evidence), signed URLs, admin writes, and background scheduler |
| `BIOMETRIC_ENCRYPTION_KEY` | **Yes** | **Server-side only.** Fernet key for encrypting stored face embeddings |
| `INITIAL_ADMIN_SETUP_TOKEN` | Optional | One-time secret for `/api/v1/auth/provision-initial-admin` |
| `FACE_RECOGNITION_BACKEND` | Optional | `auto` (default), `sface`, `insightface`, `facenet`, or `disabled` |
| `TIMETABLE_SCHEDULER_ENABLED` | Optional | `true` (default) |
| `ALLOW_TEST_MODE_WHEN_NO_CAMERA` | Optional | Set to `false` in production |

### Optional YOLOv8n Phone Detection Model

`Dockerfile` automatically downloads open-licensed OpenCV **YuNet** (face detection & head pose) and **SFace** (128-D face recognition) weights during build.  
To enable mobile phone detection (`yolov8n.onnx`, ~12.8 MB) in the container, mount a persistent volume at `/app/models` containing `yolov8n.onnx`.

---

## 2. Deploy the Frontend on Vercel

Root `vercel.json` is preconfigured to build `desktop/` with `ELECTRON_SKIP_BINARY_DOWNLOAD=1`.

1. In Vercel, import the private GitHub repository `smart-attendance-system`.
2. Leave **Root Directory** as `.` (repo root) — `vercel.json` handles install, build, output (`desktop/dist`), headers (`Permissions-Policy: camera=(self)`), and SPA rewrites.
3. Add these **public** Environment Variables in Vercel Project Settings:

| Variable | Example |
|---|---|
| `VITE_SUPABASE_URL` | `https://YOUR_PROJECT_REF.supabase.co` |
| `VITE_SUPABASE_PUBLISHABLE_KEY` | `sb_publishable_...` |
| `VITE_API_BASE_URL` | `https://YOUR_BACKEND_DOMAIN/api/v1` |
| `VITE_APP_TIMEZONE` | `Asia/Kolkata` |
| `VITE_APP_NAME` | `PresentX` |

> **Security:** Never add `SUPABASE_SERVICE_ROLE_KEY`, `SUPABASE_JWT_SECRET`, `DATABASE_URL`, or `BIOMETRIC_ENCRYPTION_KEY` to Vercel!

4. Deploy and copy your live Vercel URL (e.g. `https://smart-attendance-system.vercel.app`).
5. Update `CORS_ORIGINS` on your backend host to include that exact Vercel URL.

---

## 3. Supabase Auth Redirect Configuration

In **Supabase Dashboard → Authentication → URL Configuration**:
- Set **Site URL** to your Vercel URL (`https://your-app.vercel.app`).
- Add your Vercel URL (and preview URLs if used) to **Redirect URLs**.
- Enable **Google Provider** if you want Google OAuth login active in production.

---

## 4. Hardware & Infrastructure Notes

- **Student Live Face Capture & Examination Monitoring (Browser Webcam):** Works on Vercel over HTTPS via browser `getUserMedia`, uploading captured frames to the external FastAPI backend.
- **USB Hardware Camera Discovery (`/api/v1/cameras/discover`):** Only detects cameras physically attached to the machine running the FastAPI backend. On a cloud server this returns 0 USB devices; classroom RTSP streams or running a local classroom edge backend instance are required for room-level CCTV feeds.
- **Electron Desktop Build:** Preserved intact in `desktop/` (`npm run electron:build`).
