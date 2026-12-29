import React, { useCallback, useEffect, useState } from "react";
import { Camera, Download, Plus, Search, Upload, Users } from "lucide-react";
import { apiDownload, apiRequest } from "@/services/api";
import { useAuthStore } from "@/store/useAuthStore";
import { Badge, Modal, PageHeader } from "@/components/ui/Primitives";
import { LiveFaceCapture } from "@/components/students/LiveFaceCapture";
import type { ClassSection, Department, Student, Subgroup } from "@/types";

export function StudentsPage() {
  const { profile } = useAuthStore();
  const isAdmin = profile?.role === "admin";

  const [students, setStudents] = useState<Student[]>([]);
  const [departments, setDepartments] = useState<Department[]>([]);
  const [sections, setSections] = useState<ClassSection[]>([]);
  const [subgroups, setSubgroups] = useState<Subgroup[]>([]);
  const [search, setSearch] = useState("");
  const [sgFilter, setSgFilter] = useState("");
  const [selectedIds, setSelectedIds] = useState<string[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [addOpen, setAddOpen] = useState(false);
  const [photoTarget, setPhotoTarget] = useState<Student | null>(null);
  const [consent, setConsent] = useState(true);
  const [registeringFace, setRegisteringFace] = useState(false);

  const [form, setForm] = useState({
    full_name: "",
    roll_number: "",
    enrollment_number: "",
    email: "",
    department_id: "",
    class_section_id: "",
    subgroup_id: "",
    branch: "CS",
    semester: 3,
    batch: "D",
    academic_year: "2026-27",
    biometric_consent: false,
    non_biometric_alternative: false,
  });

  const load = useCallback(async () => {
    try {
      const params = new URLSearchParams();
      if (search) params.set("search", search);
      if (sgFilter) params.set("subgroup_id", sgFilter);
      const [stuList, deptList, secList, sgList] = await Promise.all([
        apiRequest<Student[]>(`/students?${params.toString()}`),
        apiRequest<Department[]>("/academic/departments"),
        apiRequest<ClassSection[]>("/academic/sections"),
        apiRequest<Subgroup[]>("/academic/subgroups"),
      ]);
      setStudents(stuList);
      setDepartments(deptList);
      setSections(secList);
      setSubgroups(sgList);
      if (!form.department_id && deptList[0]) {
        setForm((prev) => ({
          ...prev,
          department_id: deptList[0].id,
          class_section_id: secList[0]?.id || "",
        }));
      }
    } catch (err) {
      setError((err as Error).message);
    }
  }, [search, sgFilter]);

  useEffect(() => {
    void load();
  }, [load]);

  const handleAdd = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    try {
      const created = await apiRequest<Student>("/students", {
        method: "POST",
        body: JSON.stringify({ ...form, subgroup_id: form.subgroup_id || null }),
      });
      setAddOpen(false);
      setForm({ ...form, full_name: "", roll_number: "", enrollment_number: "", email: "" });
      setNotice("Student registered! Now capture their live biometric face below.");
      setConsent(true);
      setPhotoTarget(created);
      await load();
    } catch (err) {
      setError((err as Error).message);
    }
  };

  const handleBulkSubgroup = async (sgId: string | null) => {
    if (selectedIds.length === 0) return;
    try {
      await apiRequest("/students/subgroups/bulk-assign", {
        method: "POST",
        body: JSON.stringify({ student_ids: selectedIds, subgroup_id: sgId }),
      });
      setNotice(`Assigned subgroup to ${selectedIds.length} students.`);
      setSelectedIds([]);
      await load();
    } catch (err) {
      setError((err as Error).message);
    }
  };

  const handlePhotoUpload = async (file: File) => {
    if (!photoTarget) return;
    setError(null);
    setRegisteringFace(true);
    const fd = new FormData();
    fd.append("file", file);
    fd.append("biometric_consent", String(consent));
    try {
      const res = await apiRequest<{ embedding_saved: boolean; warnings: string[] }>(
        `/students/${photoTarget.id}/photo`,
        { method: "POST", body: fd },
      );
      setNotice(
        res.embedding_saved
          ? "Live photo saved to private bucket & encrypted face embedding generated."
          : `Photo saved privately. ${res.warnings.join(" ")}`,
      );
      setPhotoTarget(null);
      await load();
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setRegisteringFace(false);
    }
  };

  const handleCsvImport = async (file: File) => {
    if (!departments[0] || !sections[0]) return;
    const fd = new FormData();
    fd.append("department_id", departments[0].id);
    fd.append("class_section_id", sections[0].id);
    fd.append("file", file);
    try {
      const res = await apiRequest<{ created: number; errors: string[] }>("/students/import/csv", {
        method: "POST",
        body: fd,
      });
      setNotice(`Imported ${res.created} students (${res.errors.length} errors).`);
      await load();
    } catch (err) {
      setError((err as Error).message);
    }
  };

  return (
    <div>
      <PageHeader
        title="Student Management"
        subtitle="Manage Batch D students, B1/B2 laboratory subgroups, private photographs & biometric consent"
        actions={
          <>
            <button onClick={() => void apiDownload("/students/export/csv", "presentx_students.csv")} className="btn-secondary">
              <Download className="h-4 w-4" />
              Export CSV
            </button>
            {isAdmin && (
              <label className="btn-secondary cursor-pointer">
                <Upload className="h-4 w-4" />
                Import CSV
                <input
                  type="file"
                  accept=".csv"
                  className="hidden"
                  onChange={(e) => e.target.files?.[0] && void handleCsvImport(e.target.files[0])}
                />
              </label>
            )}
            {isAdmin && (
              <button onClick={() => setAddOpen(true)} className="btn-primary">
                <Plus className="h-4 w-4" />
                Add Student
              </button>
            )}
          </>
        }
      />

      {error && <div className="mb-4 rounded-xl border border-rose-200 bg-rose-50 px-4 py-2.5 text-xs text-rose-700">{error}</div>}
      {notice && <div className="mb-4 rounded-xl border border-emerald-200 bg-emerald-50 px-4 py-2.5 text-xs text-emerald-700">{notice}</div>}

      {/* Filters & Bulk Subgroup Assignment */}
      <div className="card-surface mb-4 p-4 flex flex-wrap items-center justify-between gap-3">
        <div className="flex flex-wrap items-center gap-3 flex-1">
          <div className="relative flex-1 max-w-sm">
            <Search className="absolute left-3 top-2.5 h-4 w-4 text-slate-400" />
            <input
              className="input-field pl-9"
              placeholder="Search name, roll, enrollment, email..."
              value={search}
              onChange={(e) => setSearch(e.target.value)}
            />
          </div>
          <select className="input-field w-44" value={sgFilter} onChange={(e) => setSgFilter(e.target.value)}>
            <option value="">All Subgroups</option>
            {subgroups.map((sg) => (
              <option key={sg.id} value={sg.id}>{sg.code} — {sg.name}</option>
            ))}
            <option value="unassigned">Subgroup Not Assigned</option>
          </select>
        </div>

        {isAdmin && selectedIds.length > 0 && (
          <div className="flex items-center gap-2">
            <span className="text-xs font-medium text-slate-600">{selectedIds.length} selected:</span>
            {subgroups.map((sg) => (
              <button key={sg.id} onClick={() => void handleBulkSubgroup(sg.id)} className="btn-secondary py-1 text-xs">
                Assign {sg.code}
              </button>
            ))}
          </div>
        )}
      </div>

      <div className="card-surface overflow-x-auto">
        <table className="w-full text-left text-sm">
          <thead className="bg-slate-50 text-xs uppercase tracking-wider text-slate-500">
            <tr>
              {isAdmin && <th className="px-4 py-3 w-8" />}
              <th className="px-4 py-3">Student</th>
              <th className="px-4 py-3">Roll / Enrollment</th>
              <th className="px-4 py-3">Subgroup</th>
              <th className="px-4 py-3">Biometric</th>
              <th className="px-4 py-3">Status</th>
              <th className="px-4 py-3 text-right">Actions</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100">
            {students.length === 0 ? (
              <tr>
                <td colSpan={7} className="px-5 py-10 text-center text-xs text-slate-400">
                  <Users className="mx-auto mb-2 h-6 w-6 opacity-50" />
                  No students registered yet. Add students individually or import a CSV file.
                </td>
              </tr>
            ) : (
              students.map((stu) => (
                <tr key={stu.id} className="hover:bg-slate-50/70">
                  {isAdmin && (
                    <td className="px-4 py-3">
                      <input
                        type="checkbox"
                        checked={selectedIds.includes(stu.id)}
                        onChange={(e) =>
                          setSelectedIds((prev) =>
                            e.target.checked ? [...prev, stu.id] : prev.filter((id) => id !== stu.id),
                          )
                        }
                      />
                    </td>
                  )}
                  <td className="px-4 py-3">
                    <p className="font-semibold text-slate-900">{stu.full_name}</p>
                    <p className="text-xs text-slate-500">{stu.email}</p>
                  </td>
                  <td className="px-4 py-3 text-xs text-slate-700">
                    <p className="font-medium">{stu.roll_number}</p>
                    <p className="text-slate-500">{stu.enrollment_number}</p>
                  </td>
                  <td className="px-4 py-3">
                    {stu.student_subgroups ? (
                      <Badge tone={stu.student_subgroups.code === "B1" ? "indigo" : "violet"}>
                        {stu.student_subgroups.code}
                      </Badge>
                    ) : (
                      <Badge tone="amber">SUBGROUP NOT ASSIGNED</Badge>
                    )}
                  </td>
                  <td className="px-4 py-3">
                    {stu.face_registered ? (
                      <Badge tone="emerald">Registered</Badge>
                    ) : stu.non_biometric_alternative ? (
                      <Badge tone="sky">Non-Biometric</Badge>
                    ) : (
                      <Badge tone="slate">Pending</Badge>
                    )}
                  </td>
                  <td className="px-4 py-3">
                    <Badge tone={stu.status === "active" ? "emerald" : "slate"}>{stu.status}</Badge>
                  </td>
                  <td className="px-4 py-3 text-right">
                    <button
                      onClick={() => setPhotoTarget(stu)}
                      className="btn-secondary py-1 px-2.5 text-xs"
                    >
                      <Camera className="h-3.5 w-3.5" />
                      Face Photo
                    </button>
                  </td>
                </tr>
              ))
            )}
          </tbody>
        </table>
      </div>

      {/* Add Student Modal */}
      <Modal open={addOpen} title="Register New Student" onClose={() => setAddOpen(false)}>
        <form onSubmit={handleAdd} className="space-y-3 text-sm">
          <div>
            <label className="text-xs font-medium text-slate-600">Full Name</label>
            <input className="input-field mt-1" value={form.full_name} onChange={(e) => setForm({ ...form, full_name: e.target.value })} required />
          </div>
          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="text-xs font-medium text-slate-600">Roll Number</label>
              <input className="input-field mt-1" value={form.roll_number} onChange={(e) => setForm({ ...form, roll_number: e.target.value })} required />
            </div>
            <div>
              <label className="text-xs font-medium text-slate-600">Enrollment Number</label>
              <input className="input-field mt-1" value={form.enrollment_number} onChange={(e) => setForm({ ...form, enrollment_number: e.target.value })} required />
            </div>
          </div>
          <div>
            <label className="text-xs font-medium text-slate-600">Email</label>
            <input type="email" className="input-field mt-1" value={form.email} onChange={(e) => setForm({ ...form, email: e.target.value })} required />
          </div>
          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="text-xs font-medium text-slate-600">Subgroup (B1 / B2)</label>
              <select className="input-field mt-1" value={form.subgroup_id} onChange={(e) => setForm({ ...form, subgroup_id: e.target.value })}>
                <option value="">Not assigned yet</option>
                {subgroups.map((sg) => (
                  <option key={sg.id} value={sg.id}>{sg.code}</option>
                ))}
              </select>
            </div>
            <div>
              <label className="text-xs font-medium text-slate-600">Academic Year</label>
              <input className="input-field mt-1" value={form.academic_year} onChange={(e) => setForm({ ...form, academic_year: e.target.value })} />
            </div>
          </div>
          <div className="flex flex-col gap-1.5 pt-1 text-xs text-slate-600">
            <label className="flex items-center gap-2">
              <input type="checkbox" checked={form.biometric_consent} onChange={(e) => setForm({ ...form, biometric_consent: e.target.checked })} />
              Student provided biometric attendance consent
            </label>
            <label className="flex items-center gap-2">
              <input type="checkbox" checked={form.non_biometric_alternative} onChange={(e) => setForm({ ...form, non_biometric_alternative: e.target.checked })} />
              Opted for non-biometric manual attendance alternative
            </label>
          </div>
          <div className="flex justify-end gap-2 pt-3">
            <button type="button" onClick={() => setAddOpen(false)} className="btn-secondary">Cancel</button>
            <button type="submit" className="btn-primary">
              <Camera className="h-4 w-4" />
              Register &amp; Capture Face
            </button>
          </div>
        </form>
      </Modal>

      {/* Live Face Capture & Upload Modal */}
      <Modal
        open={Boolean(photoTarget)}
        title={`Biometric Face Registration — ${photoTarget?.full_name || ""}`}
        onClose={() => setPhotoTarget(null)}
        maxWidth="max-w-xl"
      >
        <div className="space-y-4 text-sm">
          <p className="text-xs text-slate-600">
            Capture a live webcam frame or upload a photograph. Images are stored inside the{" "}
            <strong>private</strong> Supabase Storage bucket <code>student-photos</code>, and
            encrypted face embeddings are saved to <code>face-embeddings</code>.
          </p>
          <label className="flex items-center gap-2 text-xs text-slate-700 rounded-xl bg-slate-50 px-3 py-2 border border-slate-200">
            <input type="checkbox" checked={consent} onChange={(e) => setConsent(e.target.checked)} />
            Student biometric consent confirmed for face embedding extraction
          </label>
          {photoTarget && (
            <LiveFaceCapture busy={registeringFace} onRegister={handlePhotoUpload} />
          )}
        </div>
      </Modal>
    </div>
  );
}
