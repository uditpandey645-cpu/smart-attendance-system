import React, { useCallback, useEffect, useState } from "react";
import { BookOpen, Building2, GraduationCap, Plus } from "lucide-react";
import { apiRequest } from "@/services/api";
import { useAuthStore } from "@/store/useAuthStore";
import { Badge, Modal, PageHeader } from "@/components/ui/Primitives";
import type { AcademicSession, Department, Faculty, Subject } from "@/types";

export function FacultyPage() {
  const isAdmin = useAuthStore((s) => s.profile?.role === "admin");
  const [faculty, setFaculty] = useState<Faculty[]>([]);
  const [departments, setDepartments] = useState<Department[]>([]);
  const [open, setOpen] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [form, setForm] = useState({ department_id: "", employee_code: "", full_name: "", designation: "Faculty", email: "" });

  const load = useCallback(async () => {
    try {
      const [fac, depts] = await Promise.all([
        apiRequest<Faculty[]>("/academic/faculty"),
        apiRequest<Department[]>("/academic/departments"),
      ]);
      setFaculty(fac);
      setDepartments(depts);
      if (!form.department_id && depts[0]) setForm((p) => ({ ...p, department_id: depts[0].id }));
    } catch (err) {
      setError((err as Error).message);
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  const handleSave = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      await apiRequest("/academic/faculty", {
        method: "POST",
        body: JSON.stringify({ ...form, employee_code: form.employee_code || null, email: form.email || null }),
      });
      setOpen(false);
      await load();
    } catch (err) {
      setError((err as Error).message);
    }
  };

  return (
    <div>
      <PageHeader
        title="Faculty Management"
        subtitle="Official ITM Gwalior faculty directory loaded from Supabase PostgreSQL"
        actions={
          isAdmin && (
            <button onClick={() => setOpen(true)} className="btn-primary">
              <Plus className="h-4 w-4" />
              Add Faculty
            </button>
          )
        }
      />
      {error && <div className="mb-4 rounded-xl border border-rose-200 bg-rose-50 px-4 py-2.5 text-xs text-rose-700">{error}</div>}
      <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
        {faculty.map((f) => (
          <div key={f.id} className="card-surface p-5">
            <div className="flex items-start justify-between gap-2">
              <div className="flex items-center gap-3">
                <div className="rounded-xl bg-sky-50 p-2.5 text-sky-600">
                  <GraduationCap className="h-5 w-5" />
                </div>
                <div>
                  <h3 className="font-semibold text-slate-900">{f.full_name}</h3>
                  <p className="text-xs text-slate-500">{f.employee_code || "—"} • {f.departments?.code || "CSE"}</p>
                </div>
              </div>
              <Badge tone={f.status === "active" ? "emerald" : "slate"}>{f.status}</Badge>
            </div>
            <div className="mt-4 flex flex-wrap gap-1.5">
              {(f.subject_faculty || []).map((sf, i) => (
                <Badge key={i} tone="indigo">{sf.subjects?.code} {sf.subjects?.name}</Badge>
              ))}
              {(!f.subject_faculty || f.subject_faculty.length === 0) && (
                <span className="text-xs text-slate-400">No subjects mapped yet</span>
              )}
            </div>
          </div>
        ))}
      </div>

      <Modal open={open} title="Add Faculty Member" onClose={() => setOpen(false)}>
        <form onSubmit={handleSave} className="space-y-3 text-sm">
          <input className="input-field" placeholder="Full Name" value={form.full_name} onChange={(e) => setForm({ ...form, full_name: e.target.value })} required />
          <input className="input-field" placeholder="Employee Code (optional)" value={form.employee_code} onChange={(e) => setForm({ ...form, employee_code: e.target.value })} />
          <input className="input-field" placeholder="Email (optional)" type="email" value={form.email} onChange={(e) => setForm({ ...form, email: e.target.value })} />
          <select className="input-field" value={form.department_id} onChange={(e) => setForm({ ...form, department_id: e.target.value })}>
            {departments.map((d) => (
              <option key={d.id} value={d.id}>{d.code} — {d.name}</option>
            ))}
          </select>
          <div className="flex justify-end gap-2 pt-2">
            <button type="button" onClick={() => setOpen(false)} className="btn-secondary">Cancel</button>
            <button type="submit" className="btn-primary">Save</button>
          </div>
        </form>
      </Modal>
    </div>
  );
}

export function DepartmentsPage() {
  const isAdmin = useAuthStore((s) => s.profile?.role === "admin");
  const [departments, setDepartments] = useState<Department[]>([]);
  const [sessions, setSessions] = useState<AcademicSession[]>([]);
  const [open, setOpen] = useState(false);
  const [form, setForm] = useState({ code: "", name: "", hod_name: "", description: "" });

  const load = useCallback(async () => {
    const [d, s] = await Promise.all([
      apiRequest<Department[]>("/academic/departments"),
      apiRequest<AcademicSession[]>("/academic/sessions"),
    ]);
    setDepartments(d);
    setSessions(s);
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  const handleSave = async (e: React.FormEvent) => {
    e.preventDefault();
    await apiRequest("/academic/departments", { method: "POST", body: JSON.stringify(form) });
    setOpen(false);
    await load();
  };

  return (
    <div>
      <PageHeader
        title="Departments & Academic Sessions"
        subtitle="Multi-department academic hierarchy configured for future semesters and batches"
        actions={
          isAdmin && (
            <button onClick={() => setOpen(true)} className="btn-primary">
              <Plus className="h-4 w-4" />
              Add Department
            </button>
          )
        }
      />
      <div className="grid gap-4 md:grid-cols-2 mb-6">
        {departments.map((d) => (
          <div key={d.id} className="card-surface p-5 flex items-start gap-4">
            <div className="rounded-xl bg-indigo-50 p-3 text-indigo-600">
              <Building2 className="h-6 w-6" />
            </div>
            <div>
              <div className="flex items-center gap-2">
                <h3 className="font-bold text-slate-900">{d.code}</h3>
                <Badge tone="emerald">Active</Badge>
              </div>
              <p className="text-sm text-slate-700">{d.name}</p>
              <p className="mt-1 text-xs text-slate-500">{d.institute_name}</p>
              {d.description && <p className="mt-1 text-xs text-slate-400">{d.description}</p>}
            </div>
          </div>
        ))}
      </div>

      <div className="card-surface p-5">
        <h3 className="text-sm font-semibold text-slate-900 mb-3">Academic Sessions</h3>
        <div className="grid gap-3 md:grid-cols-3">
          {sessions.map((s) => (
            <div key={s.id} className="rounded-xl border border-slate-200 p-4">
              <div className="flex items-center justify-between">
                <p className="font-semibold text-sm text-slate-900">{s.name}</p>
                {s.is_current && <Badge tone="indigo">Current</Badge>}
              </div>
              <p className="mt-1 text-xs text-slate-500">{s.start_date} → {s.end_date}</p>
              <p className="mt-0.5 text-[11px] text-slate-400">Timezone: {s.timezone}</p>
            </div>
          ))}
        </div>
      </div>

      <Modal open={open} title="Add Department" onClose={() => setOpen(false)}>
        <form onSubmit={handleSave} className="space-y-3 text-sm">
          <input className="input-field" placeholder="Code (e.g., AIML)" value={form.code} onChange={(e) => setForm({ ...form, code: e.target.value })} required />
          <input className="input-field" placeholder="Full Name" value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} required />
          <input className="input-field" placeholder="HOD Name (optional)" value={form.hod_name} onChange={(e) => setForm({ ...form, hod_name: e.target.value })} />
          <div className="flex justify-end gap-2 pt-2">
            <button type="button" onClick={() => setOpen(false)} className="btn-secondary">Cancel</button>
            <button type="submit" className="btn-primary">Save</button>
          </div>
        </form>
      </Modal>
    </div>
  );
}

export function SubjectsPage() {
  const [subjects, setSubjects] = useState<Subject[]>([]);
  useEffect(() => {
    void apiRequest<Subject[]>("/academic/subjects").then(setSubjects).catch(() => undefined);
  }, []);

  return (
    <div>
      <PageHeader
        title="Subjects"
        subtitle="Official ITM Gwalior CS 3rd Semester subjects & faculty mappings (Labs kept separate from faculty)"
      />
      <div className="card-surface overflow-x-auto">
        <table className="w-full text-left text-sm">
          <thead className="bg-slate-50 text-xs uppercase tracking-wider text-slate-500">
            <tr>
              <th className="px-5 py-3">Code</th>
              <th className="px-5 py-3">Subject</th>
              <th className="px-5 py-3">Type</th>
              <th className="px-5 py-3">Semester</th>
              <th className="px-5 py-3">Assigned Faculty</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100">
            {subjects.map((s) => (
              <tr key={s.id} className="hover:bg-slate-50/70">
                <td className="px-5 py-3 font-semibold text-indigo-700 flex items-center gap-2">
                  <BookOpen className="h-4 w-4 text-indigo-400" />
                  {s.code}
                </td>
                <td className="px-5 py-3 font-medium text-slate-900">{s.name}</td>
                <td className="px-5 py-3"><Badge tone={s.subject_type === "pbl" ? "violet" : "sky"}>{s.subject_type}</Badge></td>
                <td className="px-5 py-3 text-slate-600">Sem {s.semester}</td>
                <td className="px-5 py-3 text-slate-700">
                  {(s.subject_faculty || []).map((sf) => sf.faculty?.full_name).filter(Boolean).join(", ") || "Unassigned"}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
