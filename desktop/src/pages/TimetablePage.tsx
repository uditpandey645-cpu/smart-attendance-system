import React, { useCallback, useEffect, useState } from "react";
import { CalendarDays, Download, Plus, SearchCheck, Trash2 } from "lucide-react";
import { clsx } from "clsx";
import { apiDownload, apiRequest } from "@/services/api";
import { useAuthStore } from "@/store/useAuthStore";
import { Badge, Modal, PageHeader } from "@/components/ui/Primitives";
import type { ActiveLectureResponse, Faculty, Subject, TimetableActivity } from "@/types";

const DAYS = [
  { id: 1, name: "Monday" },
  { id: 2, name: "Tuesday" },
  { id: 3, name: "Wednesday" },
  { id: 4, name: "Thursday" },
  { id: 5, name: "Friday" },
];

const TIME_SLOTS = [
  { start: "11:00:00", end: "11:50:00", label: "11:00–11:50" },
  { start: "11:50:00", end: "12:40:00", label: "11:50–12:40" },
  { start: "12:40:00", end: "13:30:00", label: "12:40–01:30" },
  { start: "13:30:00", end: "14:20:00", label: "01:30–02:20" },
  { start: "14:20:00", end: "14:50:00", label: "02:20–02:50" },
  { start: "14:50:00", end: "15:40:00", label: "02:50–03:40" },
  { start: "15:40:00", end: "16:30:00", label: "03:40–04:30" },
  { start: "16:30:00", end: "17:20:00", label: "04:30–05:20" },
];

function coversSlot(act: TimetableActivity, slotStart: string, slotEnd: string): boolean {
  return act.start_time <= slotStart && act.end_time >= slotEnd;
}

export function TimetablePage() {
  const { profile } = useAuthStore();
  const isAdmin = profile?.role === "admin";

  const [timetable, setTimetable] = useState<any>(null);
  const [activities, setActivities] = useState<TimetableActivity[]>([]);
  const [subjects, setSubjects] = useState<Subject[]>([]);
  const [faculty, setFaculty] = useState<Faculty[]>([]);
  const [view, setView] = useState<"weekly" | "daily">("weekly");
  const [selectedDay, setSelectedDay] = useState<number>(1);
  const [activeInfo, setActiveInfo] = useState<ActiveLectureResponse | null>(null);
  const [testTime, setTestTime] = useState("");
  const [testSubgroup, setTestSubgroup] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [modalOpen, setModalOpen] = useState(false);

  const [form, setForm] = useState({
    day_of_week: 1,
    period_start: 1,
    period_end: 1,
    start_time: "11:00:00",
    end_time: "11:50:00",
    activity_type: "lecture",
    activity_name: "",
    subject_code: "",
    faculty_id: "",
    subgroup_code: "",
    classroom: "CR 304",
    is_continuous: false,
    duration_minutes: 50,
    attendance_enabled: true,
    observation_interval_minutes: 5,
  });

  const load = useCallback(async () => {
    try {
      setError(null);
      const data = await apiRequest<{ timetable: any; activities: TimetableActivity[] }>("/timetable");
      setTimetable(data.timetable);
      setActivities(data.activities);
      const [subList, facList, active] = await Promise.all([
        apiRequest<Subject[]>("/academic/subjects"),
        apiRequest<Faculty[]>("/academic/faculty"),
        apiRequest<ActiveLectureResponse>("/timetable/active-lecture"),
      ]);
      setSubjects(subList);
      setFaculty(facList);
      setActiveInfo(active);
    } catch (err) {
      setError((err as Error).message);
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  const runClockTest = async () => {
    const params = new URLSearchParams();
    if (testTime) params.set("at", testTime);
    if (testSubgroup) params.set("subgroup", testSubgroup);
    try {
      const res = await apiRequest<ActiveLectureResponse>(`/timetable/active-lecture?${params.toString()}`);
      setActiveInfo(res);
    } catch (err) {
      setError((err as Error).message);
    }
  };

  const handleSave = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!timetable?.id) return;
    try {
      await apiRequest("/timetable/activities", {
        method: "POST",
        body: JSON.stringify({
          ...form,
          timetable_id: timetable.id,
          faculty_id: form.faculty_id || null,
          subgroup_code: form.subgroup_code || null,
          expected_observations: form.attendance_enabled ? Math.floor(form.duration_minutes / form.observation_interval_minutes) : 0,
        }),
      });
      setModalOpen(false);
      await load();
    } catch (err) {
      setError((err as Error).message);
    }
  };

  const handleDelete = async (id: string) => {
    if (!confirm("Delete this timetable activity?")) return;
    try {
      await apiRequest(`/timetable/activities/${id}`, { method: "DELETE" });
      await load();
    } catch (err) {
      setError((err as Error).message);
    }
  };

  const activeIds = new Set((activeInfo?.active_activities || []).map((a) => a.id));

  const cardStyle = (act: TimetableActivity) => {
    if (activeIds.has(act.id)) return "bg-indigo-600 text-white border-indigo-700 ring-2 ring-indigo-300";
    if (act.activity_type === "lunch") return "bg-slate-100 text-slate-600 border-slate-200";
    if (act.activity_type === "lab") return "bg-amber-50 text-amber-950 border-amber-200";
    if (act.activity_type === "pbl") return "bg-violet-50 text-violet-950 border-violet-200";
    return "bg-sky-50/70 text-slate-900 border-sky-200/80";
  };

  return (
    <div>
      <PageHeader
        title="Timetable Management"
        subtitle={
          timetable
            ? `${timetable.name} • w.e.f. ${timetable.effective_from} • Default Room: ${timetable.default_room}`
            : "Official ITM Gwalior Batch D Weekly Timetable"
        }
        actions={
          <>
            <div className="flex rounded-xl border border-slate-200 bg-white p-0.5">
              <button
                onClick={() => setView("weekly")}
                className={clsx("rounded-lg px-3 py-1.5 text-xs font-medium", view === "weekly" ? "bg-indigo-600 text-white" : "text-slate-600")}
              >
                Weekly
              </button>
              <button
                onClick={() => setView("daily")}
                className={clsx("rounded-lg px-3 py-1.5 text-xs font-medium", view === "daily" ? "bg-indigo-600 text-white" : "text-slate-600")}
              >
                Day-wise
              </button>
            </div>
            <button onClick={() => void apiDownload("/timetable/export/csv", "presentx_timetable.csv")} className="btn-secondary">
              <Download className="h-4 w-4" />
              CSV
            </button>
            <button onClick={() => void apiDownload("/timetable/export/json", "presentx_timetable.json")} className="btn-secondary">
              <Download className="h-4 w-4" />
              JSON
            </button>
            {isAdmin && (
              <button onClick={() => setModalOpen(true)} className="btn-primary">
                <Plus className="h-4 w-4" />
                Add Class
              </button>
            )}
          </>
        }
      />

      {error && (
        <div className="mb-4 rounded-xl border border-rose-200 bg-rose-50 px-4 py-3 text-xs text-rose-700">{error}</div>
      )}

      {/* Clock Verification Bar */}
      <div className="card-surface mb-5 p-4 flex flex-wrap items-center justify-between gap-4">
        <div className="flex items-center gap-3">
          <Badge tone={activeInfo?.status === "in_progress" ? "indigo" : activeInfo?.status === "niwd" ? "rose" : "amber"}>
            {activeInfo?.label || "LOADING"}
          </Badge>
          <span className="text-xs text-slate-600">
            {activeInfo?.current_day} {activeInfo?.current_date} • {activeInfo?.current_time_12h} ({activeInfo?.timezone})
          </span>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <input
            type="datetime-local"
            className="input-field w-auto py-1.5 text-xs"
            value={testTime}
            onChange={(e) => setTestTime(e.target.value)}
            title="Test active lecture resolution at a specific IST date/time"
          />
          <select
            className="input-field w-28 py-1.5 text-xs"
            value={testSubgroup}
            onChange={(e) => setTestSubgroup(e.target.value)}
          >
            <option value="">All Subgroups</option>
            <option value="B1">B1 only</option>
            <option value="B2">B2 only</option>
          </select>
          <button onClick={() => void runClockTest()} className="btn-secondary py-1.5 text-xs">
            <SearchCheck className="h-3.5 w-3.5" />
            Check Slot
          </button>
        </div>
      </div>

      {/* Legend */}
      <div className="mb-4 flex flex-wrap items-center gap-2 text-xs">
        <Badge tone="sky">Regular Lecture (50 min)</Badge>
        <Badge tone="amber">Continuous Lab (100 min • B1/B2)</Badge>
        <Badge tone="violet">PBL (100 min Continuous)</Badge>
        <Badge tone="slate">Lunch Break (No Attendance)</Badge>
        <Badge tone="indigo">Active / Highlighted Slot</Badge>
        <Badge tone="rose">Saturday: NIWD</Badge>
      </div>

      {view === "weekly" ? (
        <div className="card-surface overflow-x-auto">
          <table className="w-full min-w-[980px] border-collapse text-xs">
            <thead>
              <tr className="bg-slate-50 text-slate-600">
                <th className="border-b border-r border-slate-200 px-3 py-3 text-left font-semibold w-28">Time (IST)</th>
                {DAYS.map((d) => (
                  <th key={d.id} className="border-b border-r border-slate-200 px-3 py-3 text-left font-semibold last:border-r-0">
                    {d.name}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {TIME_SLOTS.map((slot) => (
                <tr key={slot.start} className="border-b border-slate-100 last:border-b-0">
                  <td className="border-r border-slate-200 bg-slate-50/70 px-3 py-3 font-semibold text-slate-700 whitespace-nowrap align-top">
                    {slot.label}
                  </td>
                  {DAYS.map((day) => {
                    const cellActs = activities.filter((a) => a.day_of_week === day.id && coversSlot(a, slot.start, slot.end));
                    return (
                      <td key={day.id} className="border-r border-slate-100 p-2 align-top last:border-r-0">
                        <div className="space-y-1.5">
                          {cellActs.map((act) => (
                            <div
                              key={act.id}
                              className={clsx("rounded-xl border p-2 transition", cardStyle(act))}
                            >
                              <div className="flex items-start justify-between gap-1">
                                <span className="font-semibold leading-tight">{act.activity_name}</span>
                                <div className="flex items-center gap-1 shrink-0">
                                  {act.subgroup_code && (
                                    <span className="rounded bg-slate-900/10 px-1.5 py-0.5 text-[10px] font-bold">
                                      {act.subgroup_code}
                                    </span>
                                  )}
                                  {isAdmin && act.activity_type !== "lunch" && (
                                    <button
                                      onClick={() => void handleDelete(act.id)}
                                      className="opacity-60 hover:opacity-100 text-rose-600"
                                      title="Delete"
                                    >
                                      <Trash2 className="h-3 w-3" />
                                    </button>
                                  )}
                                </div>
                              </div>
                              {act.activity_type !== "lunch" && (
                                <div className="mt-1 space-y-0.5 text-[11px] opacity-85">
                                  <p>
                                    {act.subject_code ? `${act.subject_code} • ` : ""}
                                    {act.classroom || "CR 304"}
                                  </p>
                                  <p className="truncate">
                                    {act.faculty?.full_name || (act.activity_type === "lab" ? "Faculty Unassigned" : "—")}
                                  </p>
                                  {act.is_continuous && (
                                    <p className="font-medium text-[10px]">Continuous 100-min session</p>
                                  )}
                                </div>
                              )}
                            </div>
                          ))}
                        </div>
                      </td>
                    );
                  })}
                </tr>
              ))}
            </tbody>
          </table>
          <div className="border-t border-slate-200 bg-rose-50/70 px-4 py-2.5 text-center text-xs font-semibold text-rose-800">
            SATURDAY: NIWD – NO INSTRUCTIONAL WORKING DAY (No Classes • No Attendance • No Automation)
          </div>
        </div>
      ) : (
        <div className="space-y-4">
          <div className="flex flex-wrap gap-2">
            {[...DAYS, { id: 6, name: "Saturday (NIWD)" }].map((d) => (
              <button
                key={d.id}
                onClick={() => setSelectedDay(d.id)}
                className={clsx(
                  "rounded-xl px-4 py-2 text-xs font-semibold transition",
                  selectedDay === d.id ? "bg-indigo-600 text-white" : "bg-white border border-slate-200 text-slate-700",
                )}
              >
                {d.name}
              </button>
            ))}
          </div>
          {selectedDay === 6 ? (
            <div className="card-surface p-8 text-center">
              <CalendarDays className="mx-auto h-8 w-8 text-rose-500 mb-2" />
              <h3 className="text-base font-bold text-slate-900">NIWD – NO INSTRUCTIONAL WORKING DAY</h3>
              <p className="mt-1 text-xs text-slate-500">No attendance sessions or automatic face recognition run on Saturday.</p>
            </div>
          ) : (
            <div className="grid gap-3 md:grid-cols-2">
              {activities
                .filter((a) => a.day_of_week === selectedDay)
                .map((act) => (
                  <div key={act.id} className={clsx("rounded-2xl border p-4", cardStyle(act))}>
                    <div className="flex items-center justify-between">
                      <span className="font-bold">{act.activity_name}</span>
                      <Badge tone={act.activity_type === "lab" ? "amber" : act.activity_type === "pbl" ? "violet" : "slate"}>
                        {act.subgroup_code ? `${act.activity_type.toUpperCase()} • ${act.subgroup_code}` : act.activity_type.toUpperCase()}
                      </Badge>
                    </div>
                    <p className="mt-1 text-xs opacity-80">
                      {act.start_time.slice(0, 5)} – {act.end_time.slice(0, 5)} • {act.duration_minutes} min • Room {act.classroom || "CR 304"}
                    </p>
                    <p className="mt-1 text-xs">
                      Code: {act.subject_code || "—"} • Faculty: {act.faculty?.full_name || (act.activity_type === "lab" ? "Unassigned (Admin sets)" : "—")}
                    </p>
                  </div>
                ))}
            </div>
          )}
        </div>
      )}

      <Modal open={modalOpen} title="Add Timetable Activity" onClose={() => setModalOpen(false)}>
        <form onSubmit={handleSave} className="space-y-3 text-sm">
          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="text-xs font-medium text-slate-600">Day</label>
              <select
                className="input-field mt-1"
                value={form.day_of_week}
                onChange={(e) => setForm({ ...form, day_of_week: Number(e.target.value) })}
              >
                {DAYS.map((d) => (
                  <option key={d.id} value={d.id}>{d.name}</option>
                ))}
              </select>
            </div>
            <div>
              <label className="text-xs font-medium text-slate-600">Type</label>
              <select
                className="input-field mt-1"
                value={form.activity_type}
                onChange={(e) => setForm({ ...form, activity_type: e.target.value })}
              >
                <option value="lecture">Lecture</option>
                <option value="lab">Laboratory</option>
                <option value="pbl">PBL</option>
                <option value="lunch">Lunch</option>
              </select>
            </div>
          </div>
          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="text-xs font-medium text-slate-600">Start Time (HH:MM:SS)</label>
              <input className="input-field mt-1" value={form.start_time} onChange={(e) => setForm({ ...form, start_time: e.target.value })} required />
            </div>
            <div>
              <label className="text-xs font-medium text-slate-600">End Time (HH:MM:SS)</label>
              <input className="input-field mt-1" value={form.end_time} onChange={(e) => setForm({ ...form, end_time: e.target.value })} required />
            </div>
          </div>
          <div>
            <label className="text-xs font-medium text-slate-600">Activity Name</label>
            <input className="input-field mt-1" value={form.activity_name} onChange={(e) => setForm({ ...form, activity_name: e.target.value })} placeholder="e.g., MATHS or DSA LAB" required />
          </div>
          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="text-xs font-medium text-slate-600">Subject Code</label>
              <select className="input-field mt-1" value={form.subject_code} onChange={(e) => setForm({ ...form, subject_code: e.target.value })}>
                <option value="">None</option>
                {subjects.map((s) => (
                  <option key={s.id} value={s.code}>{s.code} — {s.name}</option>
                ))}
              </select>
            </div>
            <div>
              <label className="text-xs font-medium text-slate-600">Faculty (leave blank for Labs)</label>
              <select className="input-field mt-1" value={form.faculty_id} onChange={(e) => setForm({ ...form, faculty_id: e.target.value })}>
                <option value="">Unassigned</option>
                {faculty.map((f) => (
                  <option key={f.id} value={f.id}>{f.full_name}</option>
                ))}
              </select>
            </div>
          </div>
          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="text-xs font-medium text-slate-600">Classroom</label>
              <input className="input-field mt-1" value={form.classroom} onChange={(e) => setForm({ ...form, classroom: e.target.value })} />
            </div>
            <div>
              <label className="text-xs font-medium text-slate-600">Subgroup (Optional)</label>
              <select className="input-field mt-1" value={form.subgroup_code} onChange={(e) => setForm({ ...form, subgroup_code: e.target.value })}>
                <option value="">Whole Batch</option>
                <option value="B1">B1</option>
                <option value="B2">B2</option>
              </select>
            </div>
          </div>
          <div className="flex justify-end gap-2 pt-3">
            <button type="button" onClick={() => setModalOpen(false)} className="btn-secondary">Cancel</button>
            <button type="submit" className="btn-primary">Save Activity</button>
          </div>
        </form>
      </Modal>
    </div>
  );
}
