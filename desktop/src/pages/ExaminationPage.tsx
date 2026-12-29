import React, { useCallback, useEffect, useMemo, useRef, useState } from "react";
import {
  Activity,
  AlertTriangle,
  Camera,
  Check,
  Eye,
  Play,
  Plus,
  ShieldAlert,
  Smartphone,
  Square,
  VideoOff,
  X,
} from "lucide-react";
import { API_BASE_URL, apiRequest, invalidateApiCache } from "@/services/api";
import { subscribeToTables } from "@/services/supabase";
import { Badge, Modal, PageHeader } from "@/components/ui/Primitives";
import type { AcademicSession, Department, ExamAlert, Examination } from "@/types";

interface LivePose {
  orientation: string;
  yaw: number;
  pitch: number;
  roll: number;
  confidence: number;
  bbox: [number, number, number, number];
}

interface LivePhone {
  label: string;
  confidence: number;
  bbox: [number, number, number, number];
  near_student: boolean;
}

interface AnalyzeResponse {
  backend_ready: boolean;
  backend: string;
  phone_detector_ready: boolean;
  phone_detector_backend: string;
  faces_count: number;
  persons_count: number;
  poses: LivePose[];
  phones: LivePhone[];
  recent_direction_switches: number;
  inference_ms: number;
  alerts_created: ExamAlert[];
}

const SEVERITY_TONE: Record<string, "amber" | "rose" | "sky" | "slate"> = {
  low: "sky",
  medium: "amber",
  high: "rose",
};

const CATEGORY_LABEL: Record<string, string> = {
  sustained_left_orientation: "Looking Left",
  sustained_right_orientation: "Looking Right",
  sustained_upward_orientation: "Looking Up",
  sustained_downward_orientation: "Looking Down",
  looking_away: "Looking Away",
  frequent_head_movement: "Frequent Head Movement",
  mobile_phone_detected: "Mobile Phone Detected",
  face_not_visible: "Face Missing",
  multiple_faces_detected: "Multiple Faces",
  camera_interrupted: "Camera Interrupted",
  low_camera_quality: "Low Camera Quality",
};

export function ExaminationPage() {
  const [exams, setExams] = useState<Examination[]>([]);
  const [sessions, setSessions] = useState<any[]>([]);
  const [alerts, setAlerts] = useState<ExamAlert[]>([]);
  const [departments, setDepartments] = useState<Department[]>([]);
  const [acadSessions, setAcadSessions] = useState<AcademicSession[]>([]);
  const [openCreate, setOpenCreate] = useState(false);
  const [reviewTarget, setReviewTarget] = useState<ExamAlert | null>(null);
  const [reviewNotes, setReviewNotes] = useState("");
  const [evidenceUrl, setEvidenceUrl] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  // Live monitoring console state
  const [activeSessionId, setActiveSessionId] = useState<string | null>(null);
  const [cameraActive, setCameraActive] = useState(false);
  const [cameraError, setCameraError] = useState<string | null>(null);
  const [devices, setDevices] = useState<MediaDeviceInfo[]>([]);
  const [selectedDeviceId, setSelectedDeviceId] = useState<string>("");
  const [liveTelemetry, setLiveTelemetry] = useState<AnalyzeResponse | null>(null);
  const [toastAlert, setToastAlert] = useState<ExamAlert | null>(null);

  // Configurable thresholds (tuned for responsive real-time testing with minimal false positives)
  const [runPhoneDetection, setRunPhoneDetection] = useState(true);
  const [saveEvidence, setSaveEvidence] = useState(true);
  const [yawThreshold, setYawThreshold] = useState(20);
  const [pitchDownThreshold, setPitchDownThreshold] = useState(14);
  const [phoneConfidence, setPhoneConfidence] = useState(0.38);
  const [sustainedSeconds, setSustainedSeconds] = useState(2.0);
  const [cooldownSeconds, setCooldownSeconds] = useState(12);

  const videoRef = useRef<HTMLVideoElement | null>(null);
  const overlayRef = useRef<HTMLCanvasElement | null>(null);
  const captureCanvasRef = useRef<HTMLCanvasElement | null>(null);
  const streamRef = useRef<MediaStream | null>(null);
  const loopTimerRef = useRef<number | null>(null);
  const inflightRef = useRef(false);
  const mountedRef = useRef(true);

  const [form, setForm] = useState({
    department_id: "",
    academic_session_id: "",
    title: "",
    exam_type: "mid_sem",
    exam_date: new Date().toISOString().slice(0, 10),
    start_time: "11:00:00",
    end_time: "12:30:00",
    classroom: "CR 304",
  });

  const loadAlerts = useCallback(async () => {
    try {
      const al = await apiRequest<ExamAlert[]>("/examinations/alerts?limit=100", {}, { skipCache: true });
      if (mountedRef.current) setAlerts(al);
    } catch {
      // keep existing alerts
    }
  }, []);

  const load = useCallback(async () => {
    try {
      const [ex, se, al, depts, acads] = await Promise.all([
        apiRequest<Examination[]>("/examinations"),
        apiRequest<any[]>("/examinations/sessions"),
        apiRequest<ExamAlert[]>("/examinations/alerts?limit=100"),
        apiRequest<Department[]>("/academic/departments"),
        apiRequest<AcademicSession[]>("/academic/sessions"),
      ]);
      if (!mountedRef.current) return;
      setExams(ex);
      setSessions(se);
      setAlerts(al);
      setDepartments(depts);
      setAcadSessions(acads);
      if (!form.department_id && depts[0]) {
        setForm((p) => ({ ...p, department_id: depts[0].id, academic_session_id: acads[0]?.id || "" }));
      }
    } catch (err) {
      if (mountedRef.current) setError((err as Error).message);
    }
  }, []);

  useEffect(() => {
    mountedRef.current = true;
    void load();
    const unsub = subscribeToTables("exam-live", ["examination_sessions", "examination_alerts"], () => {
      invalidateApiCache("/examinations");
      void loadAlerts();
    });
    return () => {
      mountedRef.current = false;
      unsub();
    };
  }, [load, loadAlerts]);

  const stopCameraAndLoop = useCallback(() => {
    if (loopTimerRef.current !== null) {
      window.clearInterval(loopTimerRef.current);
      loopTimerRef.current = null;
    }
    inflightRef.current = false;
    if (streamRef.current) {
      streamRef.current.getTracks().forEach((t) => {
        t.onended = null;
        t.stop();
      });
      streamRef.current = null;
    }
    if (videoRef.current) {
      videoRef.current.srcObject = null;
    }
    if (overlayRef.current) {
      const ctx = overlayRef.current.getContext("2d");
      ctx?.clearRect(0, 0, overlayRef.current.width, overlayRef.current.height);
    }
    setCameraActive(false);
    setLiveTelemetry(null);
  }, []);

  // Ensure camera & loop always stop when leaving the page
  useEffect(() => {
    return () => {
      stopCameraAndLoop();
    };
  }, [stopCameraAndLoop]);

  const drawOverlay = useCallback((res: AnalyzeResponse, srcW: number, srcH: number) => {
    const canvas = overlayRef.current;
    if (!canvas) return;
    if (canvas.width !== srcW || canvas.height !== srcH) {
      canvas.width = srcW;
      canvas.height = srcH;
    }
    const ctx = canvas.getContext("2d");
    if (!ctx) return;
    ctx.clearRect(0, 0, srcW, srcH);

    // Draw face bounding boxes & live orientation angles
    for (const p of res.poses) {
      const [x, y, w, h] = p.bbox;
      const isAlerting = p.orientation !== "forward";
      const color = isAlerting ? "#f59e0b" : "#10b981";
      ctx.strokeStyle = color;
      ctx.lineWidth = 3;
      ctx.strokeRect(x, y, w, h);

      const label = `${p.orientation.toUpperCase()}  Y:${Math.round(p.yaw)}° P:${Math.round(p.pitch)}°`;
      ctx.font = "bold 13px system-ui, sans-serif";
      const tw = ctx.measureText(label).width + 12;
      ctx.fillStyle = color;
      ctx.fillRect(x, Math.max(0, y - 24), tw, 22);
      ctx.fillStyle = "#0f172a";
      ctx.fillText(label, x + 6, Math.max(15, y - 8));
    }

    // Draw HIGH-visibility red boxes around detected mobile phones
    for (const ph of res.phones) {
      const [x, y, w, h] = ph.bbox;
      ctx.strokeStyle = "#ef4444";
      ctx.lineWidth = 4;
      ctx.strokeRect(x, y, w, h);

      const label = `PHONE ${Math.round(ph.confidence * 100)}%${ph.near_student ? " • NEAR STUDENT" : ""}`;
      ctx.font = "bold 13px system-ui, sans-serif";
      const tw = ctx.measureText(label).width + 12;
      ctx.fillStyle = "#ef4444";
      ctx.fillRect(x, Math.max(0, y - 24), tw, 22);
      ctx.fillStyle = "#ffffff";
      ctx.fillText(label, x + 6, Math.max(15, y - 8));
    }
  }, []);

  const analyzeOneFrame = useCallback(
    async (sessionId: string) => {
      if (inflightRef.current || !videoRef.current || !captureCanvasRef.current) return;
      const video = videoRef.current;
      if (video.readyState < 2 || video.videoWidth === 0) return;

      const cap = captureCanvasRef.current;
      // Downscale slightly (max 640px wide) for blazing-fast network + inference while staying crisp
      const scale = Math.min(1, 640 / video.videoWidth);
      const w = Math.round(video.videoWidth * scale);
      const h = Math.round(video.videoHeight * scale);
      cap.width = w;
      cap.height = h;
      const ctx = cap.getContext("2d");
      if (!ctx) return;
      ctx.drawImage(video, 0, 0, w, h);

      inflightRef.current = true;
      try {
        const blob = await new Promise<Blob | null>((resolve) => cap.toBlob(resolve, "image/jpeg", 0.78));
        if (!blob || !mountedRef.current) return;

        const fd = new FormData();
        fd.append("frame", blob, "frame.jpg");
        fd.append("run_phone_detection", String(runPhoneDetection));
        fd.append("yaw_threshold", String(yawThreshold));
        fd.append("pitch_down_threshold", String(pitchDownThreshold));
        fd.append("phone_confidence", String(phoneConfidence));
        fd.append("sustained_seconds", String(sustainedSeconds));
        fd.append("cooldown_seconds", String(cooldownSeconds));
        fd.append("save_evidence", String(saveEvidence));

        const res = await apiRequest<AnalyzeResponse>(
          `/examinations/sessions/${sessionId}/analyze-frame`,
          { method: "POST", body: fd },
        );
        if (!mountedRef.current) return;

        setLiveTelemetry(res);
        drawOverlay(res, w, h);

        if (res.alerts_created && res.alerts_created.length > 0) {
          const newest = res.alerts_created[0];
          setToastAlert(newest);
          setAlerts((prev) => [...res.alerts_created, ...prev].slice(0, 100));
          window.setTimeout(() => {
            setToastAlert((cur) => (cur?.id === newest.id ? null : cur));
          }, 5000);
        }
      } catch (err) {
        if (mountedRef.current) setCameraError(`AI frame analysis error: ${(err as Error).message}`);
      } finally {
        inflightRef.current = false;
      }
    },
    [
      runPhoneDetection,
      yawThreshold,
      pitchDownThreshold,
      phoneConfidence,
      sustainedSeconds,
      cooldownSeconds,
      saveEvidence,
      drawOverlay,
    ],
  );

  const startLiveCamera = useCallback(
    async (sessionId: string, deviceId?: string) => {
      stopCameraAndLoop();
      setCameraError(null);
      setActiveSessionId(sessionId);

      if (!navigator.mediaDevices?.getUserMedia) {
        setCameraError("Camera API unavailable in this window.");
        return;
      }
      try {
        const videoConstraint: MediaTrackConstraints = deviceId
          ? { deviceId: { exact: deviceId }, width: { ideal: 640 }, height: { ideal: 480 } }
          : { facingMode: "user", width: { ideal: 640 }, height: { ideal: 480 } };
        const stream = await navigator.mediaDevices.getUserMedia({ video: videoConstraint, audio: false });
        streamRef.current = stream;

        // Detect camera interruption / disconnect immediately and report alert
        stream.getVideoTracks().forEach((track) => {
          track.onended = () => {
            setCameraActive(false);
            setCameraError("Camera feed was interrupted or disconnected!");
            void apiRequest(`/examinations/sessions/${sessionId}/camera-interrupted`, {
              method: "POST",
              body: JSON.stringify({ reason: "Camera track ended during active examination monitoring." }),
            })
              .then(() => void loadAlerts())
              .catch(() => undefined);
          };
        });

        if (videoRef.current) {
          videoRef.current.srcObject = stream;
          await videoRef.current.play();
        }
        setCameraActive(true);

        const all = await navigator.mediaDevices.enumerateDevices();
        const vids = all.filter((d) => d.kind === "videoinput");
        setDevices(vids);
        if (!deviceId && vids[0]?.deviceId) setSelectedDeviceId(vids[0].deviceId);

        if (!API_BASE_URL) {
          setCameraError(
            "Live camera preview active. To run real-time YuNet head-pose & YOLOv8n phone detection, deploy the FastAPI backend (Dockerfile/render.yaml) and set VITE_API_BASE_URL in Vercel.",
          );
          return;
        }

        // Non-blocking frame sampling loop (every 650 ms; skips while previous frame is processing)
        loopTimerRef.current = window.setInterval(() => {
          void analyzeOneFrame(sessionId);
        }, 650);
      } catch (err) {
        const msg = (err as Error).message || "Unable to open camera.";
        setCameraError(msg);
        void apiRequest(`/examinations/sessions/${sessionId}/camera-interrupted`, {
          method: "POST",
          body: JSON.stringify({ reason: `Camera access failed: ${msg}` }),
        })
          .then(() => void loadAlerts())
          .catch(() => undefined);
      }
    },
    [stopCameraAndLoop, analyzeOneFrame, loadAlerts],
  );

  // Restart sampling interval cleanly when user adjusts threshold sliders while monitoring
  useEffect(() => {
    if (cameraActive && activeSessionId && API_BASE_URL) {
      if (loopTimerRef.current !== null) window.clearInterval(loopTimerRef.current);
      loopTimerRef.current = window.setInterval(() => {
        void analyzeOneFrame(activeSessionId);
      }, 650);
    }
  }, [cameraActive, activeSessionId, analyzeOneFrame]);

  const handleCreateExam = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      await apiRequest("/examinations", { method: "POST", body: JSON.stringify(form) });
      setOpenCreate(false);
      await load();
    } catch (err) {
      setError((err as Error).message);
    }
  };

  const handleStartMonitoring = async (examId: string) => {
    setError(null);
    try {
      const session = await apiRequest<any>("/examinations/sessions/start", {
        method: "POST",
        body: JSON.stringify({
          examination_id: examId,
          yaw_threshold: yawThreshold,
          pitch_down_threshold: pitchDownThreshold,
          sustained_seconds: sustainedSeconds,
          cooldown_seconds: cooldownSeconds,
        }),
      });
      await load();
      await startLiveCamera(session.id, selectedDeviceId || undefined);
    } catch (err) {
      setError((err as Error).message);
    }
  };

  const handleStopMonitoring = async (sessionId: string) => {
    if (activeSessionId === sessionId) {
      stopCameraAndLoop();
      setActiveSessionId(null);
    }
    try {
      await apiRequest(`/examinations/sessions/${sessionId}/stop`, { method: "POST" });
      await load();
    } catch (err) {
      setError((err as Error).message);
    }
  };

  const handleReview = async (status: "reviewed" | "dismissed" | "flagged_for_followup") => {
    if (!reviewTarget) return;
    try {
      await apiRequest(`/examinations/alerts/${reviewTarget.id}/review`, {
        method: "PATCH",
        body: JSON.stringify({ review_status: status, review_notes: reviewNotes }),
      });
      setReviewTarget(null);
      setReviewNotes("");
      setEvidenceUrl(null);
      await loadAlerts();
    } catch (err) {
      setError((err as Error).message);
    }
  };

  const openReviewModal = async (alert: ExamAlert) => {
    setReviewTarget(alert);
    setReviewNotes(alert.review_notes || "");
    setEvidenceUrl(null);
    if (alert.evidence_storage_path) {
      try {
        const res = await apiRequest<{ signed_url: string }>(`/examinations/alerts/${alert.id}/evidence-url`);
        setEvidenceUrl(res.signed_url);
      } catch {
        // ignore if evidence missing
      }
    }
  };

  const summary = useMemo(() => {
    const high = alerts.filter((a) => a.severity === "high").length;
    const phones = alerts.filter((a) => a.alert_category === "mobile_phone_detected").length;
    const pending = alerts.filter((a) => a.review_status === "pending").length;
    return { total: alerts.length, high, phones, pending };
  }, [alerts]);

  const primaryPose = liveTelemetry?.poses?.[0];
  const phoneDetectedNow = (liveTelemetry?.phones?.length || 0) > 0;

  return (
    <div>
      <PageHeader
        title="AI Examination Monitoring"
        subtitle="Real-time head-pose, gaze, movement, multiple-face & YOLOv8 mobile phone detection"
        actions={
          <button onClick={() => setOpenCreate(true)} className="btn-primary">
            <Plus className="h-4 w-4" />
            Schedule Exam
          </button>
        }
      />

      {toastAlert && (
        <div className="mb-4 flex items-center justify-between gap-3 rounded-xl border border-rose-300 bg-rose-600 px-4 py-3 text-white shadow-lg">
          <div className="flex items-center gap-2.5 text-sm font-semibold">
            <ShieldAlert className="h-5 w-5 shrink-0" />
            <span>
              {(toastAlert.severity || "high").toUpperCase()} ALERT:{" "}
              {CATEGORY_LABEL[toastAlert.alert_category] || toastAlert.alert_category} (
              {Math.round(toastAlert.confidence * 100)}%)
            </span>
          </div>
          <button onClick={() => setToastAlert(null)} className="text-xs underline opacity-90">
            Dismiss
          </button>
        </div>
      )}

      <div className="mb-5 flex gap-3 rounded-xl border border-amber-200 bg-amber-50 p-3.5 text-xs text-amber-900">
        <AlertTriangle className="h-4 w-4 shrink-0 mt-0.5 text-amber-600" />
        <p>
          <strong>Academic Integrity Notice:</strong> Alerts indicate suspicious patterns for human faculty review only —{" "}
          <strong>never proof of cheating</strong>. Continuous video is never recorded; only optional alert snapshots are saved privately.
        </p>
      </div>

      {error && <div className="mb-4 rounded-xl border border-rose-200 bg-rose-50 px-4 py-2.5 text-xs text-rose-700">{error}</div>}

      {/* Live AI Monitoring Console */}
      <div className="grid gap-6 lg:grid-cols-12 mb-6">
        <div className="lg:col-span-8 card-surface p-5 space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div className="flex items-center gap-2">
              <Camera className="h-4 w-4 text-indigo-600" />
              <h3 className="text-sm font-semibold text-slate-900">Live Camera &amp; AI Overlay</h3>
              {cameraActive ? (
                <Badge tone={phoneDetectedNow ? "rose" : "emerald"}>
                  {phoneDetectedNow ? "PHONE DETECTED" : "MONITORING LIVE"}
                </Badge>
              ) : (
                <Badge tone="slate">CAMERA IDLE</Badge>
              )}
            </div>
            <div className="flex items-center gap-2">
              {devices.length > 1 && (
                <select
                  className="input-field py-1 text-xs w-44"
                  value={selectedDeviceId}
                  onChange={(e) => {
                    setSelectedDeviceId(e.target.value);
                    if (activeSessionId && cameraActive) void startLiveCamera(activeSessionId, e.target.value);
                  }}
                >
                  {devices.map((d, i) => (
                    <option key={d.deviceId || i} value={d.deviceId}>
                      {d.label || `Camera ${i + 1}`}
                    </option>
                  ))}
                </select>
              )}
              {cameraActive && activeSessionId && (
                <button
                  onClick={() => void handleStopMonitoring(activeSessionId)}
                  className="btn-danger py-1.5 px-3 text-xs"
                >
                  <Square className="h-3.5 w-3.5" />
                  Stop Monitoring
                </button>
              )}
            </div>
          </div>

          <div className="relative overflow-hidden rounded-2xl bg-slate-950 aspect-video border border-slate-200">
            <video ref={videoRef} autoPlay playsInline muted className="h-full w-full object-contain" />
            <canvas ref={overlayRef} className="pointer-events-none absolute inset-0 h-full w-full object-contain" />
            {!cameraActive && (
              <div className="absolute inset-0 flex flex-col items-center justify-center gap-2 text-center text-slate-300 px-6">
                <VideoOff className="h-8 w-8 text-slate-500" />
                <p className="text-sm font-medium">No active live camera stream</p>
                <p className="text-xs text-slate-400">
                  Click <strong>Monitor</strong> on any scheduled examination below (or resume an active session) to start real-time YuNet head-pose + YOLOv8 phone detection.
                </p>
              </div>
            )}
          </div>

          {cameraError && (
            <div className="rounded-xl border border-rose-200 bg-rose-50 px-3.5 py-2 text-xs text-rose-700">
              {cameraError}
            </div>
          )}

          {/* Live AI Telemetry Strip */}
          <div className="grid grid-cols-2 sm:grid-cols-5 gap-2.5 text-center">
            <div className="rounded-xl bg-slate-50 p-2.5">
              <p className="text-[10px] uppercase text-slate-500 font-semibold">Orientation</p>
              <p className={`text-sm font-bold ${primaryPose && primaryPose.orientation !== "forward" ? "text-amber-600" : "text-emerald-600"}`}>
                {primaryPose ? primaryPose.orientation.toUpperCase() : cameraActive ? "MISSING" : "—"}
              </p>
            </div>
            <div className="rounded-xl bg-slate-50 p-2.5">
              <p className="text-[10px] uppercase text-slate-500 font-semibold">Yaw / Pitch</p>
              <p className="text-sm font-bold text-slate-900 tabular-nums">
                {primaryPose ? `${Math.round(primaryPose.yaw)}° / ${Math.round(primaryPose.pitch)}°` : "—"}
              </p>
            </div>
            <div className="rounded-xl bg-slate-50 p-2.5">
              <p className="text-[10px] uppercase text-slate-500 font-semibold">Faces</p>
              <p className={`text-sm font-bold ${(liveTelemetry?.faces_count || 0) > 1 ? "text-rose-600" : "text-slate-900"}`}>
                {liveTelemetry?.faces_count ?? 0}
              </p>
            </div>
            <div className={`rounded-xl p-2.5 ${phoneDetectedNow ? "bg-rose-100" : "bg-slate-50"}`}>
              <p className="text-[10px] uppercase text-slate-500 font-semibold flex items-center justify-center gap-1">
                <Smartphone className="h-3 w-3" /> Phone
              </p>
              <p className={`text-sm font-bold ${phoneDetectedNow ? "text-rose-700" : "text-emerald-600"}`}>
                {phoneDetectedNow ? `${Math.round(liveTelemetry!.phones[0].confidence * 100)}%` : cameraActive ? "CLEAR" : "—"}
              </p>
            </div>
            <div className="rounded-xl bg-slate-50 p-2.5">
              <p className="text-[10px] uppercase text-slate-500 font-semibold flex items-center justify-center gap-1">
                <Activity className="h-3 w-3" /> Switches / ms
              </p>
              <p className="text-sm font-bold text-slate-900 tabular-nums">
                {liveTelemetry ? `${liveTelemetry.recent_direction_switches} / ${Math.round(liveTelemetry.inference_ms)}` : "—"}
              </p>
            </div>
          </div>
          <canvas ref={captureCanvasRef} className="hidden" />
        </div>

        {/* Detection Controls & Stats */}
        <div className="lg:col-span-4 space-y-4">
          <div className="grid grid-cols-2 gap-3">
            <div className="card-surface p-4"><p className="text-[11px] text-slate-500">Total Alerts</p><p className="mt-1 text-2xl font-bold text-slate-900">{summary.total}</p></div>
            <div className="card-surface p-4"><p className="text-[11px] text-rose-600">High Severity</p><p className="mt-1 text-2xl font-bold text-rose-600">{summary.high}</p></div>
            <div className="card-surface p-4"><p className="text-[11px] text-rose-700">Phone Alerts</p><p className="mt-1 text-2xl font-bold text-rose-700">{summary.phones}</p></div>
            <div className="card-surface p-4"><p className="text-[11px] text-amber-700">Pending Review</p><p className="mt-1 text-2xl font-bold text-amber-700">{summary.pending}</p></div>
          </div>

          <div className="card-surface p-4 space-y-3 text-xs">
            <h3 className="text-sm font-semibold text-slate-900">Detection Thresholds</h3>
            <label className="flex items-center justify-between gap-2 text-slate-700">
              <span>YOLOv8 Phone Detection</span>
              <input type="checkbox" checked={runPhoneDetection} onChange={(e) => setRunPhoneDetection(e.target.checked)} />
            </label>
            <label className="flex items-center justify-between gap-2 text-slate-700">
              <span>Save Evidence Snapshot on Alert</span>
              <input type="checkbox" checked={saveEvidence} onChange={(e) => setSaveEvidence(e.target.checked)} />
            </label>
            <div>
              <div className="flex justify-between text-slate-600 mb-1"><span>Yaw Threshold (Left/Right)</span><span>{yawThreshold}°</span></div>
              <input type="range" min={12} max={40} value={yawThreshold} onChange={(e) => setYawThreshold(Number(e.target.value))} className="w-full" />
            </div>
            <div>
              <div className="flex justify-between text-slate-600 mb-1"><span>Pitch Down Threshold</span><span>{pitchDownThreshold}°</span></div>
              <input type="range" min={8} max={30} value={pitchDownThreshold} onChange={(e) => setPitchDownThreshold(Number(e.target.value))} className="w-full" />
            </div>
            <div>
              <div className="flex justify-between text-slate-600 mb-1"><span>Phone Confidence</span><span>{Math.round(phoneConfidence * 100)}%</span></div>
              <input type="range" min={25} max={80} value={Math.round(phoneConfidence * 100)} onChange={(e) => setPhoneConfidence(Number(e.target.value) / 100)} className="w-full" />
            </div>
            <div>
              <div className="flex justify-between text-slate-600 mb-1"><span>Sustained Duration</span><span>{sustainedSeconds}s</span></div>
              <input type="range" min={1} max={8} step={0.5} value={sustainedSeconds} onChange={(e) => setSustainedSeconds(Number(e.target.value))} className="w-full" />
            </div>
            <div>
              <div className="flex justify-between text-slate-600 mb-1"><span>Alert Cooldown</span><span>{cooldownSeconds}s</span></div>
              <input type="range" min={5} max={45} value={cooldownSeconds} onChange={(e) => setCooldownSeconds(Number(e.target.value))} className="w-full" />
            </div>
          </div>
        </div>
      </div>

      {/* Scheduled Exams & Active Sessions */}
      <div className="grid gap-6 lg:grid-cols-2 mb-6">
        <div className="card-surface p-5">
          <h3 className="text-sm font-semibold text-slate-900 mb-3">Scheduled Examinations</h3>
          <div className="space-y-2.5">
            {exams.length === 0 ? (
              <p className="text-xs text-slate-400 py-4 text-center">No examinations scheduled yet. Click &ldquo;Schedule Exam&rdquo; to begin.</p>
            ) : (
              exams.map((ex) => (
                <div key={ex.id} className="rounded-xl border border-slate-200 p-3.5 flex items-center justify-between gap-3">
                  <div>
                    <p className="font-semibold text-sm text-slate-900">{ex.title}</p>
                    <p className="text-xs text-slate-500">
                      {ex.exam_date} • {ex.start_time.slice(0, 5)}–{ex.end_time.slice(0, 5)} • Room {ex.classroom}
                    </p>
                  </div>
                  <div className="flex items-center gap-2">
                    <Badge tone={ex.status === "active" ? "indigo" : "slate"}>{ex.status}</Badge>
                    <button onClick={() => void handleStartMonitoring(ex.id)} className="btn-primary py-1 px-2.5 text-xs">
                      <Play className="h-3.5 w-3.5" />
                      Monitor
                    </button>
                  </div>
                </div>
              ))
            )}
          </div>
        </div>

        <div className="card-surface p-5">
          <h3 className="text-sm font-semibold text-slate-900 mb-3">Monitoring Sessions</h3>
          <div className="space-y-2.5">
            {sessions.length === 0 ? (
              <p className="text-xs text-slate-400 py-4 text-center">No monitoring sessions started yet.</p>
            ) : (
              sessions.slice(0, 8).map((s) => (
                <div key={s.id} className="rounded-xl border border-slate-200 p-3.5 flex items-center justify-between gap-3">
                  <div>
                    <p className="font-semibold text-sm text-slate-900">{s.examinations?.title || "Exam Session"}</p>
                    <p className="text-xs text-slate-500">
                      Room {s.classroom} • Detected: {s.students_detected} • Alerts: {s.alert_count}
                    </p>
                  </div>
                  <div className="flex items-center gap-2">
                    <Badge tone={s.status === "monitoring" ? "rose" : "slate"}>{s.status}</Badge>
                    {s.status === "monitoring" && activeSessionId !== s.id && (
                      <button onClick={() => void startLiveCamera(s.id, selectedDeviceId || undefined)} className="btn-secondary py-1 px-2.5 text-xs">
                        <Camera className="h-3.5 w-3.5" />
                        Resume
                      </button>
                    )}
                    {s.status === "monitoring" && (
                      <button onClick={() => void handleStopMonitoring(s.id)} className="btn-secondary py-1 px-2.5 text-xs">
                        <Square className="h-3.5 w-3.5" />
                        Stop
                      </button>
                    )}
                  </div>
                </div>
              ))
            )}
          </div>
        </div>
      </div>

      {/* Real-Time Alerts Table */}
      <div className="card-surface overflow-x-auto">
        <div className="border-b border-slate-100 px-5 py-4 flex items-center justify-between">
          <h3 className="text-sm font-semibold text-slate-900 flex items-center gap-2">
            <ShieldAlert className="h-4 w-4 text-rose-500" />
            Real-Time Violation &amp; Orientation History
          </h3>
          <Badge tone="slate">{alerts.length} alerts</Badge>
        </div>
        <table className="w-full text-left text-sm">
          <thead className="bg-slate-50 text-xs uppercase tracking-wider text-slate-500">
            <tr>
              <th className="px-4 py-3">Time</th>
              <th className="px-4 py-3">Violation Type</th>
              <th className="px-4 py-3">Severity</th>
              <th className="px-4 py-3">Student / Exam</th>
              <th className="px-4 py-3">Confidence</th>
              <th className="px-4 py-3">Status</th>
              <th className="px-4 py-3 text-right">Action</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100">
            {alerts.length === 0 ? (
              <tr>
                <td colSpan={7} className="px-5 py-8 text-center text-xs text-slate-400">
                  No examination alerts recorded yet. Start monitoring above to run live AI detection.
                </td>
              </tr>
            ) : (
              alerts.map((a) => (
                <tr key={a.id} className="hover:bg-slate-50/70">
                  <td className="px-4 py-3 text-xs text-slate-600 whitespace-nowrap">{new Date(a.occurred_at).toLocaleTimeString()}</td>
                  <td className="px-4 py-3 font-medium text-slate-900">
                    {CATEGORY_LABEL[a.alert_category] || a.alert_category.replaceAll("_", " ")}
                  </td>
                  <td className="px-4 py-3">
                    <Badge tone={SEVERITY_TONE[a.severity || "low"] || "slate"}>
                      {(a.severity || "low").toUpperCase()}
                    </Badge>
                  </td>
                  <td className="px-4 py-3 text-xs text-slate-600">
                    <p>{a.students ? `${a.students.full_name} (${a.students.roll_number})` : "Unidentified subject"}</p>
                    <p className="text-slate-400">{a.examination_sessions?.examinations?.title || a.examination_sessions?.classroom || ""}</p>
                  </td>
                  <td className="px-4 py-3 text-xs tabular-nums">{Math.round(a.confidence * 100)}%</td>
                  <td className="px-4 py-3">
                    <Badge tone={a.review_status === "pending" ? "amber" : a.review_status === "dismissed" ? "slate" : "emerald"}>
                      {a.review_status}
                    </Badge>
                  </td>
                  <td className="px-4 py-3 text-right">
                    <button onClick={() => void openReviewModal(a)} className="btn-secondary py-1 px-2.5 text-xs">
                      <Eye className="h-3.5 w-3.5" />
                      Review
                    </button>
                  </td>
                </tr>
              ))
            )}
          </tbody>
        </table>
      </div>

      <Modal open={openCreate} title="Schedule Examination" onClose={() => setOpenCreate(false)}>
        <form onSubmit={handleCreateExam} className="space-y-3 text-sm">
          <input className="input-field" placeholder="Examination Title (e.g., CS 303 Mid-Sem)" value={form.title} onChange={(e) => setForm({ ...form, title: e.target.value })} required />
          <div className="grid grid-cols-2 gap-3">
            <select className="input-field" value={form.exam_type} onChange={(e) => setForm({ ...form, exam_type: e.target.value })}>
              <option value="mid_sem">Mid Semester</option>
              <option value="end_sem">End Semester</option>
              <option value="practical">Practical</option>
              <option value="internal">Internal</option>
            </select>
            <input type="date" className="input-field" value={form.exam_date} onChange={(e) => setForm({ ...form, exam_date: e.target.value })} required />
          </div>
          <div className="grid grid-cols-3 gap-3">
            <input className="input-field" value={form.start_time} onChange={(e) => setForm({ ...form, start_time: e.target.value })} placeholder="11:00:00" />
            <input className="input-field" value={form.end_time} onChange={(e) => setForm({ ...form, end_time: e.target.value })} placeholder="12:30:00" />
            <input className="input-field" value={form.classroom} onChange={(e) => setForm({ ...form, classroom: e.target.value })} placeholder="CR 304" />
          </div>
          <div className="flex justify-end gap-2 pt-2">
            <button type="button" onClick={() => setOpenCreate(false)} className="btn-secondary">Cancel</button>
            <button type="submit" className="btn-primary">Create Exam</button>
          </div>
        </form>
      </Modal>

      <Modal open={Boolean(reviewTarget)} title="Faculty Review of Alert Indicator" onClose={() => setReviewTarget(null)}>
        <div className="space-y-4 text-sm">
          <div className="flex flex-wrap items-center gap-2 text-xs text-slate-600">
            <strong>{reviewTarget ? CATEGORY_LABEL[reviewTarget.alert_category] || reviewTarget.alert_category : ""}</strong>
            <Badge tone={SEVERITY_TONE[reviewTarget?.severity || "low"] || "slate"}>
              {(reviewTarget?.severity || "low").toUpperCase()}
            </Badge>
            <span>Confidence: <strong>{reviewTarget ? Math.round(reviewTarget.confidence * 100) : 0}%</strong></span>
          </div>
          {evidenceUrl && (
            <img src={evidenceUrl} alt="Alert evidence snapshot" className="w-full rounded-xl border border-slate-200" />
          )}
          <textarea
            className="input-field"
            rows={3}
            placeholder="Add faculty review notes..."
            value={reviewNotes}
            onChange={(e) => setReviewNotes(e.target.value)}
          />
          <div className="flex justify-end gap-2">
            <button onClick={() => void handleReview("dismissed")} className="btn-secondary">
              <X className="h-4 w-4" />
              Dismiss
            </button>
            <button onClick={() => void handleReview("reviewed")} className="btn-primary">
              <Check className="h-4 w-4" />
              Mark as Reviewed
            </button>
          </div>
        </div>
      </Modal>
    </div>
  );
}

export function ExamReportsPage() {
  const [alerts, setAlerts] = useState<ExamAlert[]>([]);
  useEffect(() => {
    void apiRequest<ExamAlert[]>("/examinations/alerts").then(setAlerts).catch(() => undefined);
  }, []);

  const counts = alerts.reduce<Record<string, number>>((acc, a) => {
    acc[a.review_status] = (acc[a.review_status] || 0) + 1;
    return acc;
  }, {});

  return (
    <div>
      <PageHeader title="Examination Reports" subtitle="Summary of faculty-reviewed orientation & phone indicators" />
      <div className="grid gap-4 sm:grid-cols-4 mb-6">
        <div className="card-surface p-4"><p className="text-xs text-slate-500">Total Indicators</p><p className="mt-1 text-2xl font-bold">{alerts.length}</p></div>
        <div className="card-surface p-4"><p className="text-xs text-amber-700">Pending Review</p><p className="mt-1 text-2xl font-bold text-amber-700">{counts.pending || 0}</p></div>
        <div className="card-surface p-4"><p className="text-xs text-emerald-700">Reviewed</p><p className="mt-1 text-2xl font-bold text-emerald-700">{counts.reviewed || 0}</p></div>
        <div className="card-surface p-4"><p className="text-xs text-slate-500">Dismissed</p><p className="mt-1 text-2xl font-bold text-slate-600">{counts.dismissed || 0}</p></div>
      </div>
      <div className="card-surface p-5 text-xs text-slate-500">
        All examination alerts are persisted inside Supabase table <code>examination_alerts</code> with severity levels (<code>low</code> / <code>medium</code> / <code>high</code>) and RLS access control.
      </div>
    </div>
  );
}
