import React, { useCallback, useEffect, useState } from "react";
import { Camera, CheckCircle2, Pause, Play, ShieldCheck, Square } from "lucide-react";
import { apiRequest } from "@/services/api";
import { subscribeToTables } from "@/services/supabase";
import { useAuthStore } from "@/store/useAuthStore";
import { Badge, EmptyState, Modal, PageHeader } from "@/components/ui/Primitives";
import type { AttendanceRecord, AttendanceSession } from "@/types";

export function SmartAttendancePage() {
  const { profile } = useAuthStore();
  const canControl = profile?.role === "admin" || profile?.role === "faculty";

  const [sessions, setSessions] = useState<AttendanceSession[]>([]);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [detail, setDetail] = useState<{ session: AttendanceSession; records: AttendanceRecord[]; observations: any[] } | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const [overrideTarget, setOverrideTarget] = useState<AttendanceRecord | null>(null);
  const [overrideStatus, setOverrideStatus] = useState("manual_present");
  const [overrideReason, setOverrideReason] = useState("");

  const loadSessions = useCallback(async () => {
    try {
      const list = await apiRequest<AttendanceSession[]>("/attendance/sessions?limit=30");
      setSessions(list);
      if (!selectedId && list.length > 0) {
        setSelectedId(list[0].id);
      }
    } catch (err) {
      setError((err as Error).message);
    }
  }, [selectedId]);

  const loadDetail = useCallback(async (id: string) => {
    try {
      const res = await apiRequest<{ session: AttendanceSession; records: AttendanceRecord[]; observations: any[] }>(`/attendance/sessions/${id}`);
      setDetail(res);
    } catch (err) {
      setError((err as Error).message);
    }
  }, []);

  useEffect(() => {
    void loadSessions();
    return subscribeToTables(
      "smart-attendance-live",
      ["attendance_sessions", "attendance_observations", "attendance_records"],
      () => {
        void loadSessions();
        if (selectedId) void loadDetail(selectedId);
      },
    );
  }, [loadSessions, loadDetail, selectedId]);

  useEffect(() => {
    if (selectedId) void loadDetail(selectedId);
  }, [selectedId, loadDetail]);

  const startAutoSession = async () => {
    setBusy(true);
    setError(null);
    try {
      await apiRequest("/attendance/sessions/start", { method: "POST", body: JSON.stringify({}) });
      await loadSessions();
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setBusy(false);
    }
  };

  const sessionAction = async (action: "pause" | "resume" | "stop" | "finalize") => {
    if (!selectedId) return;
    setBusy(true);
    setError(null);
    try {
      await apiRequest(`/attendance/sessions/${selectedId}/action/${action}`, { method: "POST" });
      await loadDetail(selectedId);
      await loadSessions();
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setBusy(false);
    }
  };

  const triggerObserve = async () => {
    if (!selectedId) return;
    setBusy(true);
    setError(null);
    try {
      await apiRequest(`/attendance/sessions/${selectedId}/observe`, { method: "POST" });
      await loadDetail(selectedId);
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setBusy(false);
    }
  };

  const submitOverride = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!overrideTarget || !selectedId) return;
    try {
      await apiRequest(`/attendance/records/${overrideTarget.id}/override`, {
        method: "PATCH",
        body: JSON.stringify({ status: overrideStatus, reason: overrideReason }),
      });
      setOverrideTarget(null);
      setOverrideReason("");
      await loadDetail(selectedId);
    } catch (err) {
      setError((err as Error).message);
    }
  };

  const s = detail?.session;

  return (
    <div>
      <PageHeader
        title="Smart Attendance"
        subtitle="Real-time automated attendance driven by official timetable & AI face recognition"
        actions={
          canControl && (
            <button onClick={() => void startAutoSession()} disabled={busy} className="btn-primary">
              <Play className="h-4 w-4" />
              Start Active Lecture Session
            </button>
          )
        }
      />

      {error && (
        <div className="mb-4 rounded-xl border border-rose-200 bg-rose-50 px-4 py-3 text-xs text-rose-700">{error}</div>
      )}

      <div className="grid gap-6 lg:grid-cols-12">
        {/* Session selector sidebar */}
        <div className="lg:col-span-4 space-y-2">
          <h3 className="text-xs font-semibold uppercase tracking-wider text-slate-500 px-1">Sessions</h3>
          {sessions.length === 0 ? (
            <EmptyState
              title="No sessions yet"
              description="Click 'Start Active Lecture Session' during a scheduled period, or wait for the automatic scheduler."
            />
          ) : (
            sessions.map((item) => (
              <button
                key={item.id}
                onClick={() => setSelectedId(item.id)}
                className={`w-full rounded-2xl border p-4 text-left transition ${
                  selectedId === item.id
                    ? "border-indigo-500 bg-indigo-50/70 shadow-sm"
                    : "border-slate-200 bg-white hover:border-slate-300"
                }`}
              >
                <div className="flex items-center justify-between gap-2">
                  <span className="font-semibold text-slate-900">{item.activity_name}</span>
                  <Badge tone={item.status === "active" ? "indigo" : item.status === "finalized" ? "emerald" : "slate"}>
                    {item.status}
                  </Badge>
                </div>
                <p className="mt-1 text-xs text-slate-500">
                  {item.session_date} • {item.subject_code || "—"} • Room {item.classroom}
                  {item.subgroup_code ? ` • ${item.subgroup_code}` : ""}
                </p>
                <p className="mt-1.5 text-xs text-slate-600 tabular-nums">
                  Obs: {item.completed_observations}/{item.expected_observations} • Present: {item.present_count}/{item.total_enrolled}
                </p>
              </button>
            ))
          )}
        </div>

        {/* Live Session Detail */}
        <div className="lg:col-span-8 space-y-5">
          {s ? (
            <>
              <div className="card-surface p-5">
                <div className="flex flex-wrap items-start justify-between gap-4">
                  <div>
                    <div className="flex items-center gap-2">
                      <h2 className="text-xl font-bold text-slate-900">{s.activity_name}</h2>
                      {s.subgroup_code && <Badge tone="violet">{s.subgroup_code}</Badge>}
                      {s.is_test_mode && <Badge tone="amber">TEST MODE</Badge>}
                    </div>
                    <p className="mt-1 text-xs text-slate-500">
                      {s.subject_code || "—"} • {s.faculty?.full_name || "Faculty Unassigned"} • Room {s.classroom} • Every {s.observation_interval_minutes} min
                    </p>
                  </div>
                  {canControl && (
                    <div className="flex flex-wrap gap-2">
                      <button onClick={() => void triggerObserve()} disabled={busy || s.status !== "active"} className="btn-primary text-xs">
                        <Camera className="h-3.5 w-3.5" />
                        Capture Observation
                      </button>
                      {s.status === "active" && (
                        <button onClick={() => void sessionAction("pause")} disabled={busy} className="btn-secondary text-xs">
                          <Pause className="h-3.5 w-3.5" />
                          Pause
                        </button>
                      )}
                      {s.status === "paused" && (
                        <button onClick={() => void sessionAction("resume")} disabled={busy} className="btn-secondary text-xs">
                          <Play className="h-3.5 w-3.5" />
                          Resume
                        </button>
                      )}
                      {s.status !== "finalized" && (
                        <>
                          <button onClick={() => void sessionAction("stop")} disabled={busy} className="btn-secondary text-xs">
                            <Square className="h-3.5 w-3.5" />
                            Stop
                          </button>
                          <button onClick={() => void sessionAction("finalize")} disabled={busy} className="btn-primary bg-emerald-600 hover:bg-emerald-700 text-xs">
                            <CheckCircle2 className="h-3.5 w-3.5" />
                            Finalize
                          </button>
                        </>
                      )}
                    </div>
                  )}
                </div>

                <div className="mt-4 grid grid-cols-2 sm:grid-cols-5 gap-3 text-center">
                  <div className="rounded-xl bg-slate-50 p-3">
                    <p className="text-[11px] text-slate-500">Enrolled</p>
                    <p className="text-lg font-bold text-slate-900">{s.total_enrolled}</p>
                  </div>
                  <div className="rounded-xl bg-emerald-50 p-3">
                    <p className="text-[11px] text-emerald-700">Present</p>
                    <p className="text-lg font-bold text-emerald-700">{s.present_count}</p>
                  </div>
                  <div className="rounded-xl bg-rose-50 p-3">
                    <p className="text-[11px] text-rose-700">Absent</p>
                    <p className="text-lg font-bold text-rose-700">{s.absent_count}</p>
                  </div>
                  <div className="rounded-xl bg-amber-50 p-3">
                    <p className="text-[11px] text-amber-800">Pending</p>
                    <p className="text-lg font-bold text-amber-800">{s.pending_count}</p>
                  </div>
                  <div className="rounded-xl bg-indigo-50 p-3">
                    <p className="text-[11px] text-indigo-700">Observations</p>
                    <p className="text-lg font-bold text-indigo-700">{s.completed_observations}/{s.expected_observations}</p>
                  </div>
                </div>
              </div>

              {/* Student Cards */}
              <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-3">
                {detail?.records.map((rec) => (
                  <div key={rec.id} className="card-surface p-4 flex flex-col justify-between gap-2">
                    <div className="flex items-start justify-between gap-2">
                      <div>
                        <p className="font-semibold text-sm text-slate-900">{rec.students?.full_name || "Student"}</p>
                        <p className="text-xs text-slate-500">
                          {rec.students?.roll_number} • {rec.students?.student_subgroups?.code || "Unassigned"}
                        </p>
                      </div>
                      <Badge
                        tone={
                          rec.status.includes("present") || rec.status === "excused"
                            ? "emerald"
                            : rec.status.includes("absent")
                            ? "rose"
                            : "amber"
                        }
                      >
                        {rec.status}
                      </Badge>
                    </div>
                    <div className="flex items-center justify-between text-xs text-slate-600 pt-2 border-t border-slate-100">
                      <span>
                        Obs: {rec.successful_observations}/{rec.valid_observations} ({rec.attendance_percentage}%)
                      </span>
                      {canControl && (
                        <button
                          onClick={() => {
                            setOverrideTarget(rec);
                            setOverrideStatus("manual_present");
                          }}
                          className="text-indigo-600 font-medium hover:underline"
                        >
                          Override
                        </button>
                      )}
                    </div>
                  </div>
                ))}
              </div>
            </>
          ) : (
            <EmptyState
              icon={<ShieldCheck className="h-6 w-6" />}
              title="Select an attendance session"
              description="Choose a session on the left to view live observations, student recognition status, and controls."
            />
          )}
        </div>
      </div>

      <Modal open={Boolean(overrideTarget)} title="Manual Attendance Correction" onClose={() => setOverrideTarget(null)}>
        <form onSubmit={submitOverride} className="space-y-4">
          <p className="text-xs text-slate-600">
            Student: <strong>{overrideTarget?.students?.full_name}</strong> ({overrideTarget?.students?.roll_number})
          </p>
          <div>
            <label className="text-xs font-medium text-slate-700">New Status</label>
            <select className="input-field mt-1" value={overrideStatus} onChange={(e) => setOverrideStatus(e.target.value)}>
              <option value="manual_present">Manual Present</option>
              <option value="manual_absent">Manual Absent</option>
              <option value="excused">Excused</option>
            </select>
          </div>
          <div>
            <label className="text-xs font-medium text-slate-700">Reason (recorded in audit log)</label>
            <textarea
              className="input-field mt-1"
              rows={3}
              value={overrideReason}
              onChange={(e) => setOverrideReason(e.target.value)}
              placeholder="Explain the manual correction"
              required
            />
          </div>
          <div className="flex justify-end gap-2">
            <button type="button" onClick={() => setOverrideTarget(null)} className="btn-secondary">Cancel</button>
            <button type="submit" className="btn-primary">Save Correction</button>
          </div>
        </form>
      </Modal>
    </div>
  );
}
