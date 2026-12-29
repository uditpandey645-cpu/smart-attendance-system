import React, { useCallback, useEffect, useState } from "react";
import { Download, Filter } from "lucide-react";
import { apiDownload, apiRequest } from "@/services/api";
import { Badge, PageHeader } from "@/components/ui/Primitives";
import type { Subject, Subgroup } from "@/types";

interface ReportRow {
  student_id: string;
  full_name: string;
  roll_number: string;
  subgroup: string;
  batch: string;
  semester: number;
  total_lectures: number;
  present_lectures: number;
  absent_lectures: number;
  pending_lectures: number;
  attendance_percentage: number;
}

export function ReportsPage() {
  const [rows, setRows] = useState<ReportRow[]>([]);
  const [subjects, setSubjects] = useState<Subject[]>([]);
  const [subgroups, setSubgroups] = useState<Subgroup[]>([]);
  const [dateFrom, setDateFrom] = useState("");
  const [dateTo, setDateTo] = useState("");
  const [subjectCode, setSubjectCode] = useState("");
  const [subgroupId, setSubgroupId] = useState("");
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    try {
      const q = new URLSearchParams();
      if (dateFrom) q.set("date_from", dateFrom);
      if (dateTo) q.set("date_to", dateTo);
      if (subjectCode) q.set("subject_code", subjectCode);
      if (subgroupId) q.set("subgroup_id", subgroupId);
      const [rep, subs, sgs] = await Promise.all([
        apiRequest<{ rows: ReportRow[] }>(`/reports/attendance?${q.toString()}`),
        apiRequest<Subject[]>("/academic/subjects"),
        apiRequest<Subgroup[]>("/academic/subgroups"),
      ]);
      setRows(rep.rows);
      setSubjects(subs);
      setSubgroups(sgs);
    } catch (err) {
      setError((err as Error).message);
    }
  }, [dateFrom, dateTo, subjectCode, subgroupId]);

  useEffect(() => {
    void load();
  }, [load]);

  const exportFile = (fmt: "csv" | "pdf") => {
    const q = new URLSearchParams({ fmt });
    if (dateFrom) q.set("date_from", dateFrom);
    if (dateTo) q.set("date_to", dateTo);
    if (subjectCode) q.set("subject_code", subjectCode);
    void apiDownload(`/reports/attendance/export?${q.toString()}`, `presentx_attendance_report.${fmt}`);
  };

  return (
    <div>
      <PageHeader
        title="Attendance Reports"
        subtitle="Student-wise, subject-wise & subgroup-wise reports generated from real Supabase records"
        actions={
          <>
            <button onClick={() => exportFile("csv")} className="btn-secondary">
              <Download className="h-4 w-4" />
              Export CSV
            </button>
            <button onClick={() => exportFile("pdf")} className="btn-primary">
              <Download className="h-4 w-4" />
              Export PDF
            </button>
          </>
        }
      />

      {error && <div className="mb-4 rounded-xl border border-rose-200 bg-rose-50 px-4 py-2.5 text-xs text-rose-700">{error}</div>}

      <div className="card-surface mb-5 p-4 grid gap-3 sm:grid-cols-2 lg:grid-cols-5 items-end">
        <div>
          <label className="text-xs font-medium text-slate-600">From Date</label>
          <input type="date" className="input-field mt-1" value={dateFrom} onChange={(e) => setDateFrom(e.target.value)} />
        </div>
        <div>
          <label className="text-xs font-medium text-slate-600">To Date</label>
          <input type="date" className="input-field mt-1" value={dateTo} onChange={(e) => setDateTo(e.target.value)} />
        </div>
        <div>
          <label className="text-xs font-medium text-slate-600">Subject</label>
          <select className="input-field mt-1" value={subjectCode} onChange={(e) => setSubjectCode(e.target.value)}>
            <option value="">All Subjects</option>
            {subjects.map((s) => (
              <option key={s.id} value={s.code}>{s.code} — {s.name}</option>
            ))}
          </select>
        </div>
        <div>
          <label className="text-xs font-medium text-slate-600">Subgroup</label>
          <select className="input-field mt-1" value={subgroupId} onChange={(e) => setSubgroupId(e.target.value)}>
            <option value="">All Subgroups</option>
            {subgroups.map((sg) => (
              <option key={sg.id} value={sg.id}>{sg.code}</option>
            ))}
          </select>
        </div>
        <button onClick={() => void load()} className="btn-secondary">
          <Filter className="h-4 w-4" />
          Apply Filters
        </button>
      </div>

      <div className="card-surface overflow-x-auto">
        <table className="w-full text-left text-sm">
          <thead className="bg-slate-50 text-xs uppercase tracking-wider text-slate-500">
            <tr>
              <th className="px-5 py-3">Roll Number</th>
              <th className="px-5 py-3">Student Name</th>
              <th className="px-5 py-3">Subgroup</th>
              <th className="px-5 py-3">Total</th>
              <th className="px-5 py-3">Present</th>
              <th className="px-5 py-3">Absent</th>
              <th className="px-5 py-3">Attendance %</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100">
            {rows.length === 0 ? (
              <tr>
                <td colSpan={7} className="px-5 py-10 text-center text-xs text-slate-400">
                  No attendance records match the selected filters yet.
                </td>
              </tr>
            ) : (
              rows.map((r) => (
                <tr key={r.student_id} className="hover:bg-slate-50/70">
                  <td className="px-5 py-3 font-medium text-slate-900">{r.roll_number}</td>
                  <td className="px-5 py-3 text-slate-800">{r.full_name}</td>
                  <td className="px-5 py-3"><Badge tone="indigo">{r.subgroup}</Badge></td>
                  <td className="px-5 py-3 tabular-nums">{r.total_lectures}</td>
                  <td className="px-5 py-3 tabular-nums text-emerald-700 font-medium">{r.present_lectures}</td>
                  <td className="px-5 py-3 tabular-nums text-rose-700 font-medium">{r.absent_lectures}</td>
                  <td className="px-5 py-3">
                    <Badge tone={r.attendance_percentage >= 75 ? "emerald" : "rose"}>
                      {r.attendance_percentage}%
                    </Badge>
                  </td>
                </tr>
              ))
            )}
          </tbody>
        </table>
      </div>
    </div>
  );
}
