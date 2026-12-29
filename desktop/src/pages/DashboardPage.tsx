import React, { useCallback, useEffect, useState } from "react";
import {
  Activity,
  Camera,
  CalendarClock,
  CheckCircle2,
  Clock,
  GraduationCap,
  MapPin,
  RefreshCw,
  ShieldAlert,
  Users,
} from "lucide-react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { apiRequest } from "@/services/api";
import { subscribeToTables } from "@/services/supabase";
import { Badge, PageHeader, StatCard } from "@/components/ui/Primitives";
import type { ActiveLectureResponse, AttendanceSession } from "@/types";

interface DashboardPayload {
  stats: {
    total_students: number;
    total_faculty: number;
    todays_classes: number;
    todays_attendance_percent: number;
    average_attendance_percent: number;
    active_cameras: number;
    active_exam_sessions: number;
  };
  active_lecture: ActiveLectureResponse | null;
  charts: {
    subject_wise: Array<{ subject: string; percentage: number; present: number; total: number }>;
    daily_trend: Array<{ date: string; percentage: number; present: number; total: number }>;
  };
  recent_sessions: AttendanceSession[];
}

export function DashboardPage() {
  const [data, setData] = useState<DashboardPayload | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);

  const load = useCallback(async () => {
    try {
      setError(null);
      const res = await apiRequest<DashboardPayload>("/dashboard/summary");
      setData(res);
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void load();
    const unsub = subscribeToTables(
      "dashboard-live",
      ["attendance_sessions", "attendance_records", "cameras", "examination_sessions", "timetable_activities"],
      () => void load(),
    );
    const timer = window.setInterval(() => void load(), 30000);
    return () => {
      unsub();
      window.clearInterval(timer);
    };
  }, [load]);

  const active = data?.active_lecture;
  const stats = data?.stats;

  return (
    <div>
      <PageHeader
        title="Dashboard"
        subtitle="Live academic overview powered by Supabase PostgreSQL, Realtime & FastAPI"
        actions={
          <button onClick={() => void load()} className="btn-secondary">
            <RefreshCw className={`h-4 w-4 ${loading ? "animate-spin" : ""}`} />
            Refresh
          </button>
        }
      />

      {error && (
        <div className="mb-5 rounded-xl border border-amber-200 bg-amber-50 px-4 py-3 text-xs text-amber-900">
          Unable to load live dashboard data from FastAPI backend: <strong>{error}</strong>. Ensure the backend is running and Supabase credentials are configured.
        </div>
      )}

      {/* Active Lecture Hero Card */}
      <div className="mb-6 rounded-2xl bg-gradient-to-r from-indigo-600 via-indigo-700 to-violet-700 p-6 text-white shadow-lg">
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div className="space-y-2">
            <div className="flex flex-wrap items-center gap-2">
              <span className="inline-flex items-center gap-1.5 rounded-full bg-white/15 px-3 py-1 text-xs font-semibold tracking-wide">
                <span className="h-2 w-2 rounded-full bg-emerald-300 animate-pulse" />
                {active?.label || "CHECKING TIMETABLE"}
              </span>
              {active && (
                <span className="text-xs text-indigo-100">
                  {active.current_day}, {active.current_time_12h} IST
                </span>
              )}
            </div>

            {active?.status === "in_progress" && active.active_activities.length > 0 ? (
              <div className="grid gap-3 pt-1 md:grid-cols-2">
                {active.active_activities.map((act) => (
                  <div key={act.id} className="rounded-xl bg-white/10 p-4 backdrop-blur-sm border border-white/15">
                    <div className="flex items-center justify-between gap-2">
                      <h2 className="text-lg font-bold">{act.activity_name}</h2>
                      <div className="flex items-center gap-1.5">
                        {act.subject_code && (
                          <span className="rounded-md bg-white/20 px-2 py-0.5 text-xs font-semibold">
                            {act.subject_code}
                          </span>
                        )}
                        {act.subgroup_code && (
                          <span className="rounded-md bg-amber-400/90 px-2 py-0.5 text-xs font-bold text-slate-900">
                            {act.subgroup_code}
                          </span>
                        )}
                      </div>
                    </div>
                    <div className="mt-2 grid grid-cols-2 gap-y-1 text-xs text-indigo-100">
                      <span className="flex items-center gap-1.5">
                        <GraduationCap className="h-3.5 w-3.5" />
                        {act.faculty_name || "Faculty Unassigned (Lab)"}
                      </span>
                      <span className="flex items-center gap-1.5">
                        <MapPin className="h-3.5 w-3.5" />
                        Room: {act.classroom || active.default_room}
                      </span>
                      <span className="flex items-center gap-1.5">
                        <Clock className="h-3.5 w-3.5" />
                        {act.start_time_12h} – {act.end_time_12h}
                      </span>
                      <span className="flex items-center gap-1.5">
                        <CalendarClock className="h-3.5 w-3.5" />
                        {act.period_label}
                      </span>
                    </div>
                    <p className="mt-2 text-[11px] text-indigo-100/80">
                      Remaining: {act.remaining_minutes} min • Type: {act.activity_type.toUpperCase()} • Batch D • Sem 3
                    </p>
                  </div>
                ))}
              </div>
            ) : (
              <div className="pt-1">
                <h2 className="text-2xl font-bold">{active?.label || "NO ACTIVE LECTURE"}</h2>
                <p className="mt-1 text-sm text-indigo-100">
                  {active?.status === "lunch_break"
                    ? "Lunch break (02:20 PM – 02:50 PM). Automated attendance is paused."
                    : active?.status === "niwd"
                    ? "Saturday is No Instructional Working Day. No attendance sessions or automation run today."
                    : active?.status === "subgroup_not_assigned"
                    ? "Your student profile does not have a B1/B2 subgroup assigned yet. Contact your administrator."
                    : "No lecture is scheduled at this moment. Attendance automation activates automatically at scheduled period start."}
                </p>
              </div>
            )}
          </div>

          {active?.next_activity && (
            <div className="rounded-xl bg-white/10 px-4 py-3 text-xs border border-white/15 min-w-[220px]">
              <p className="uppercase tracking-wider text-indigo-200 text-[10px] font-semibold">Next Lecture</p>
              <p className="mt-1 text-sm font-bold">{active.next_activity.activity_name}</p>
              <p className="text-indigo-100">
                {active.next_activity.start_time_12h} • {active.next_activity.classroom || active.default_room}
              </p>
              <p className="text-indigo-200/80 mt-0.5">
                {active.next_activity.faculty_name || (active.next_activity.activity_type === "lab" ? "Lab Faculty Unassigned" : "")}
              </p>
            </div>
          )}
        </div>
      </div>

      {/* Real KPI Cards */}
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4 xl:grid-cols-7 mb-6">
        <StatCard label="Students" value={stats?.total_students ?? 0} icon={<Users className="h-5 w-5" />} accent="indigo" />
        <StatCard label="Faculty" value={stats?.total_faculty ?? 0} icon={<GraduationCap className="h-5 w-5" />} accent="sky" />
        <StatCard label="Today's Classes" value={stats?.todays_classes ?? 0} icon={<CalendarClock className="h-5 w-5" />} accent="indigo" />
        <StatCard label="Today's Att." value={`${stats?.todays_attendance_percent ?? 0}%`} icon={<CheckCircle2 className="h-5 w-5" />} accent="emerald" />
        <StatCard label="Average Att." value={`${stats?.average_attendance_percent ?? 0}%`} icon={<Activity className="h-5 w-5" />} accent="emerald" />
        <StatCard label="Active Cameras" value={stats?.active_cameras ?? 0} icon={<Camera className="h-5 w-5" />} accent="amber" />
        <StatCard label="Active Exams" value={stats?.active_exam_sessions ?? 0} icon={<ShieldAlert className="h-5 w-5" />} accent="rose" />
      </div>

      {/* Charts */}
      <div className="grid gap-6 lg:grid-cols-2 mb-6">
        <div className="card-surface p-5">
          <h3 className="text-sm font-semibold text-slate-900">Subject-wise Attendance (%)</h3>
          <p className="text-xs text-slate-500 mb-4">Aggregated directly from Supabase attendance_sessions</p>
          <div className="h-64">
            {data?.charts.subject_wise.length ? (
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={data.charts.subject_wise}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                  <XAxis dataKey="subject" tick={{ fontSize: 12 }} />
                  <YAxis domain={[0, 100]} tick={{ fontSize: 12 }} />
                  <Tooltip />
                  <Bar dataKey="percentage" fill="#4f46e5" radius={[8, 8, 0, 0]} />
                </BarChart>
              </ResponsiveContainer>
            ) : (
              <div className="flex h-full items-center justify-center text-xs text-slate-400">
                No finalized attendance sessions recorded yet.
              </div>
            )}
          </div>
        </div>

        <div className="card-surface p-5">
          <h3 className="text-sm font-semibold text-slate-900">Daily Attendance Trend (%)</h3>
          <p className="text-xs text-slate-500 mb-4">Last 14 recorded session dates</p>
          <div className="h-64">
            {data?.charts.daily_trend.length ? (
              <ResponsiveContainer width="100%" height="100%">
                <LineChart data={data.charts.daily_trend}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                  <XAxis dataKey="date" tick={{ fontSize: 11 }} />
                  <YAxis domain={[0, 100]} tick={{ fontSize: 12 }} />
                  <Tooltip />
                  <Line type="monotone" dataKey="percentage" stroke="#059669" strokeWidth={2.5} dot={{ r: 4 }} />
                </LineChart>
              </ResponsiveContainer>
            ) : (
              <div className="flex h-full items-center justify-center text-xs text-slate-400">
                No historical attendance trend data available yet.
              </div>
            )}
          </div>
        </div>
      </div>

      {/* Recent Attendance Sessions */}
      <div className="card-surface overflow-hidden">
        <div className="border-b border-slate-100 px-5 py-4">
          <h3 className="text-sm font-semibold text-slate-900">Recent Attendance Sessions</h3>
        </div>
        <div className="overflow-x-auto">
          <table className="w-full text-left text-sm">
            <thead className="bg-slate-50 text-xs uppercase tracking-wider text-slate-500">
              <tr>
                <th className="px-5 py-3">Date</th>
                <th className="px-5 py-3">Activity</th>
                <th className="px-5 py-3">Code</th>
                <th className="px-5 py-3">Present / Total</th>
                <th className="px-5 py-3">Status</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {data?.recent_sessions.length ? (
                data.recent_sessions.map((s) => (
                  <tr key={s.id} className="hover:bg-slate-50/70">
                    <td className="px-5 py-3 text-slate-700">{s.session_date}</td>
                    <td className="px-5 py-3 font-medium text-slate-900">{s.activity_name}</td>
                    <td className="px-5 py-3 text-slate-500">{s.subject_code || "—"}</td>
                    <td className="px-5 py-3 tabular-nums">
                      {s.present_count} / {s.total_enrolled}
                    </td>
                    <td className="px-5 py-3">
                      <Badge tone={s.status === "finalized" ? "emerald" : s.status === "active" ? "indigo" : "slate"}>
                        {s.status}
                      </Badge>
                    </td>
                  </tr>
                ))
              ) : (
                <tr>
                  <td colSpan={5} className="px-5 py-8 text-center text-xs text-slate-400">
                    No attendance sessions yet. Sessions appear automatically during scheduled ITM Gwalior lectures.
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}
