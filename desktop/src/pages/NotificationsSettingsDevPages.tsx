import React, { useCallback, useEffect, useState } from "react";
import { Bell, CheckCheck, Cpu, Database, ExternalLink, Github, Globe, KeyRound, Linkedin, Mail, Server, Shield, Sparkles, UserCheck } from "lucide-react";
import uditPortrait from "@/assets/udit-pandey.jpg";
import { apiRequest } from "@/services/api";
import { subscribeToTables } from "@/services/supabase";
import { useAuthStore } from "@/store/useAuthStore";
import { Badge, PageHeader } from "@/components/ui/Primitives";
import type { AppNotification } from "@/types";

export function NotificationsPage() {
  const [items, setItems] = useState<AppNotification[]>([]);

  const load = useCallback(async () => {
    try {
      setItems(await apiRequest<AppNotification[]>("/notifications"));
    } catch {
      // ignore
    }
  }, []);

  useEffect(() => {
    void load();
    return subscribeToTables("notifications-page", ["notifications"], () => void load());
  }, [load]);

  const markRead = async (id: string) => {
    await apiRequest(`/notifications/${id}/read`, { method: "PATCH" });
    await load();
  };

  return (
    <div>
      <PageHeader title="Notifications" subtitle="Real-time alerts from Supabase Realtime across attendance, timetable, cameras & exams" />
      <div className="space-y-2.5">
        {items.length === 0 ? (
          <div className="card-surface p-10 text-center text-xs text-slate-400">
            <Bell className="mx-auto h-6 w-6 mb-2 opacity-50" />
            No notifications yet.
          </div>
        ) : (
          items.map((n) => (
            <div
              key={n.id}
              className={`card-surface p-4 flex items-start justify-between gap-4 ${n.is_read ? "opacity-75" : "border-indigo-200 bg-indigo-50/20"}`}
            >
              <div>
                <div className="flex items-center gap-2">
                  <p className="font-semibold text-sm text-slate-900">{n.title}</p>
                  <Badge tone={n.severity === "error" ? "rose" : n.severity === "warning" ? "amber" : n.severity === "success" ? "emerald" : "indigo"}>
                    {n.category.replaceAll("_", " ")}
                  </Badge>
                </div>
                <p className="mt-1 text-xs text-slate-600">{n.message}</p>
                <p className="mt-1 text-[11px] text-slate-400">{new Date(n.created_at).toLocaleString()}</p>
              </div>
              {!n.is_read && (
                <button onClick={() => void markRead(n.id)} className="btn-secondary py-1 px-2.5 text-xs shrink-0">
                  <CheckCheck className="h-3.5 w-3.5" />
                  Mark read
                </button>
              )}
            </div>
          ))
        )}
      </div>
    </div>
  );
}

export function SettingsPage() {
  const { profile, updateProfile, updatePassword } = useAuthStore();
  const [health, setHealth] = useState<any>(null);
  const [settings, setSettings] = useState<Array<{ key: string; value: any; category: string; description?: string }>>([]);
  const [fullName, setFullName] = useState(profile?.full_name || "");
  const [phone, setPhone] = useState((profile as any)?.phone || "");
  const [newPassword, setNewPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [accountMsg, setAccountMsg] = useState<{ tone: "ok" | "err"; text: string } | null>(null);

  useEffect(() => {
    void apiRequest("/health").then(setHealth).catch(() => undefined);
    void apiRequest<any[]>("/settings").then(setSettings).catch(() => undefined);
  }, []);

  const handleSaveProfile = async (e: React.FormEvent) => {
    e.preventDefault();
    setAccountMsg(null);
    try {
      await updateProfile({ full_name: fullName, phone });
      setAccountMsg({ tone: "ok", text: "Profile updated in Supabase." });
    } catch (err) {
      setAccountMsg({ tone: "err", text: (err as Error).message });
    }
  };

  const handleChangePassword = async (e: React.FormEvent) => {
    e.preventDefault();
    setAccountMsg(null);
    if (newPassword.length < 8) {
      setAccountMsg({ tone: "err", text: "New password must be at least 8 characters." });
      return;
    }
    if (newPassword !== confirmPassword) {
      setAccountMsg({ tone: "err", text: "Passwords do not match." });
      return;
    }
    try {
      await updatePassword(newPassword);
      setNewPassword("");
      setConfirmPassword("");
      setAccountMsg({ tone: "ok", text: "Password changed successfully." });
    } catch (err) {
      setAccountMsg({ tone: "err", text: (err as Error).message });
    }
  };

  return (
    <div>
      <PageHeader title="Settings & Account Security" subtitle="Manage your Supabase profile, password, diagnostics & policy settings" />

      {accountMsg && (
        <div
          className={`mb-5 rounded-xl border px-4 py-2.5 text-xs ${
            accountMsg.tone === "ok"
              ? "border-emerald-200 bg-emerald-50 text-emerald-700"
              : "border-rose-200 bg-rose-50 text-rose-700"
          }`}
        >
          {accountMsg.text}
        </div>
      )}

      {/* User Profile & Password Change */}
      <div className="grid gap-4 md:grid-cols-2 mb-6">
        <form onSubmit={handleSaveProfile} className="card-surface p-5 space-y-3">
          <div className="flex items-center justify-between">
            <div className="flex items-center gap-2 text-indigo-600">
              <UserCheck className="h-4 w-4" />
              <h3 className="font-semibold text-sm text-slate-900">My Profile</h3>
            </div>
            <Badge tone="indigo">{(profile?.role || "student").toUpperCase()}</Badge>
          </div>
          <p className="text-xs text-slate-500">Email: {profile?.email} (Role is controlled securely in PostgreSQL)</p>
          <input className="input-field" placeholder="Full Name" value={fullName} onChange={(e) => setFullName(e.target.value)} required />
          <input className="input-field" placeholder="Phone (optional)" value={phone} onChange={(e) => setPhone(e.target.value)} />
          <button type="submit" className="btn-primary text-xs">Save Profile</button>
        </form>

        <form onSubmit={handleChangePassword} className="card-surface p-5 space-y-3">
          <div className="flex items-center gap-2 text-emerald-600">
            <KeyRound className="h-4 w-4" />
            <h3 className="font-semibold text-sm text-slate-900">Change Password</h3>
          </div>
          <p className="text-xs text-slate-500">Updates your Supabase Auth credentials securely (min 8 characters).</p>
          <input type="password" className="input-field" placeholder="New Password" value={newPassword} onChange={(e) => setNewPassword(e.target.value)} minLength={8} required />
          <input type="password" className="input-field" placeholder="Confirm New Password" value={confirmPassword} onChange={(e) => setConfirmPassword(e.target.value)} minLength={8} required />
          <button type="submit" className="btn-secondary text-xs">Update Password</button>
        </form>
      </div>

      {health && (
        <div className="grid gap-4 md:grid-cols-3 mb-6">
          <div className="card-surface p-5">
            <div className="flex items-center gap-2 mb-2 text-indigo-600"><Database className="h-4 w-4" /><h3 className="font-semibold text-sm">Supabase PostgreSQL</h3></div>
            <Badge tone={health.supabase?.reachable ? "emerald" : "amber"}>
              {health.supabase?.reachable ? "Connected" : "Configuration Needed"}
            </Badge>
            <p className="mt-2 text-xs text-slate-500">{health.supabase?.message}</p>
          </div>

          <div className="card-surface p-5">
            <div className="flex items-center gap-2 mb-2 text-violet-600"><Cpu className="h-4 w-4" /><h3 className="font-semibold text-sm">AI Vision Engine</h3></div>
            <p className="text-xs text-slate-700">Detector: <strong>{health.ai_engine?.face_detector_backend}</strong></p>
            <p className="text-xs text-slate-700">Recognizer: <strong>{health.ai_engine?.face_recognizer?.backend}</strong></p>
            <p className="text-xs text-slate-700">Head Pose: <strong>{health.ai_engine?.head_pose_backend}</strong></p>
          </div>

          <div className="card-surface p-5">
            <div className="flex items-center gap-2 mb-2 text-emerald-600"><Shield className="h-4 w-4" /><h3 className="font-semibold text-sm">Security &amp; Scheduler</h3></div>
            <p className="text-xs text-slate-700">
              Biometric Key: <strong>{health.ai_engine?.biometric_encryption_configured ? "Configured (Fernet)" : "Missing"}</strong>
            </p>
            <p className="text-xs text-slate-700">Exam Video Recording: <strong>{health.ai_engine?.exam_video_recording_enabled ? "Enabled" : "Disabled (Default)"}</strong></p>
            <p className="text-xs text-slate-700">Scheduler Status: <strong>{health.scheduler?.last_status}</strong></p>
          </div>
        </div>
      )}

      <div className="card-surface p-5 space-y-4">
        <div className="flex items-center gap-2"><Server className="h-4 w-4 text-slate-500" /><h3 className="font-semibold text-sm text-slate-900">Application Settings (Supabase)</h3></div>
        {settings.length === 0 ? (
          <p className="text-xs text-slate-400">Connect Supabase and run seed.sql to view policy settings.</p>
        ) : (
          <div className="space-y-3">
            {settings.map((s) => (
              <div key={s.key} className="rounded-xl border border-slate-200 p-4">
                <div className="flex items-center justify-between">
                  <p className="font-semibold text-xs uppercase tracking-wider text-indigo-700">{s.key}</p>
                  <Badge tone="slate">{s.category}</Badge>
                </div>
                {s.description && <p className="mt-1 text-xs text-slate-500">{s.description}</p>}
                <pre className="mt-2 overflow-x-auto rounded-lg bg-slate-50 p-3 text-[11px] text-slate-700">
                  {JSON.stringify(s.value, null, 2)}
                </pre>
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}

export function DeveloperPage() {
  const skills = [
    "Python",
    "PyTorch & TensorFlow",
    "Computer Vision",
    "Machine Learning",
    "React & Next.js",
    "TypeScript",
    "FastAPI",
    "Supabase",
    "ROS 2 & SLAM",
    "Embedded Systems",
  ];

  const featuredProjects = [
    { name: "PresentX", desc: "AI-powered face recognition attendance & examination monitoring platform." },
    { name: "Autonomous Rescue Drone Simulator", desc: "SLAM mapping, LiDAR, ROS 2, Gazebo, RViz & AI survivor detection." },
    { name: "ResqLink", desc: "Production full-stack disaster-management web platform." },
    { name: "AirMouse & Robotic Helmet Kinematics", desc: "Embedded systems, gesture control & C/C++ hardware prototypes." },
  ];

  return (
    <div className="space-y-6">
      <PageHeader title="Developer Information" subtitle="Built & Architected by Udit Pandey • PresentX Platform Metadata" />

      {/* Featured Developer Profile Card */}
      <div className="card-surface overflow-hidden">
        <div className="bg-gradient-to-r from-indigo-600 via-violet-600 to-slate-900 px-6 py-7 sm:px-8 sm:py-8 text-white">
          <div className="flex flex-col items-center gap-6 md:flex-row md:items-center md:gap-8">
            <div className="w-56 sm:w-64 md:w-72 shrink-0 overflow-hidden rounded-2xl border-4 border-white/30 bg-white shadow-2xl">
              <img
                src={uditPortrait}
                alt="Udit Pandey — Full Stack AI Engineer"
                className="block w-full h-auto aspect-[1009/1187] object-cover object-top"
              />
            </div>
            <div className="min-w-0 flex-1 space-y-2.5 text-center md:text-left">
              <div className="inline-flex items-center gap-1.5 rounded-full bg-white/15 px-3 py-1 text-[11px] font-semibold tracking-wide uppercase">
                <Sparkles className="h-3 w-3" />
                Designed &amp; Developed By
              </div>
              <h2 className="text-3xl sm:text-4xl font-bold tracking-tight">Udit Pandey</h2>
              <p className="text-base font-medium text-indigo-100">
                Full Stack AI Engineer • Computer Science Engineering, ITM Gwalior
              </p>
              <p className="max-w-xl text-sm leading-relaxed text-indigo-100/90">
                Building intelligent AI platforms, full-stack web architectures, and embedded robotics
                systems — combining computer vision, deep learning, and modern cloud engineering.
              </p>
              <div className="flex flex-wrap justify-center gap-2.5 pt-3 md:justify-start">
                <a
                  href="https://uditpandeyportfolio.vercel.app/"
                  target="_blank"
                  rel="noopener noreferrer"
                  className="inline-flex items-center gap-1.5 rounded-xl bg-white px-4 py-2 text-xs font-semibold text-indigo-700 shadow-sm transition hover:bg-indigo-50"
                >
                  <Globe className="h-4 w-4" />
                  Portfolio
                  <ExternalLink className="h-3 w-3" />
                </a>
                <a
                  href="https://github.com/uditpandey645-cpu"
                  target="_blank"
                  rel="noopener noreferrer"
                  className="inline-flex items-center gap-1.5 rounded-xl bg-white/15 px-4 py-2 text-xs font-semibold text-white transition hover:bg-white/25"
                >
                  <Github className="h-4 w-4" />
                  GitHub
                </a>
                <a
                  href="https://www.linkedin.com/in/udit-pandey-b30191384"
                  target="_blank"
                  rel="noopener noreferrer"
                  className="inline-flex items-center gap-1.5 rounded-xl bg-white/15 px-4 py-2 text-xs font-semibold text-white transition hover:bg-white/25"
                >
                  <Linkedin className="h-4 w-4" />
                  LinkedIn
                </a>
                <a
                  href="mailto:uditpandey645@gmail.com"
                  className="inline-flex items-center gap-1.5 rounded-xl bg-white/15 px-4 py-2 text-xs font-semibold text-white transition hover:bg-white/25"
                >
                  <Mail className="h-4 w-4" />
                  uditpandey645@gmail.com
                </a>
              </div>
            </div>
          </div>
        </div>

        <div className="grid gap-6 p-6 lg:grid-cols-12">
          <div className="space-y-3 lg:col-span-7">
            <h3 className="text-sm font-bold text-slate-900">About the Developer</h3>
            <p className="text-sm leading-relaxed text-slate-600">
              I&apos;m <strong>Udit Pandey</strong>, a <strong>Full Stack AI Engineer</strong> and Computer
              Science Engineering student at <strong>Institute of Technology &amp; Management, Gwalior</strong>.
              I build intelligent AI platforms, full-stack web architectures, and embedded robotics systems —
              combining computer vision, deep learning, and modern cloud engineering into reliable, real-world
              products.
            </p>
            <div className="pt-2">
              <p className="mb-2 text-xs font-semibold uppercase tracking-wider text-slate-500">
                Core Skills &amp; Focus Areas
              </p>
              <div className="flex flex-wrap gap-1.5">
                {skills.map((skill) => (
                  <Badge key={skill} tone="indigo">
                    {skill}
                  </Badge>
                ))}
              </div>
            </div>
          </div>

          <div className="space-y-2.5 lg:col-span-5">
            <h3 className="text-sm font-bold text-slate-900">Other Featured Projects</h3>
            <div className="space-y-2">
              {featuredProjects.map((proj) => (
                <div key={proj.name} className="rounded-xl border border-slate-200 bg-slate-50/70 px-3.5 py-2.5">
                  <p className="text-xs font-semibold text-slate-900">{proj.name}</p>
                  <p className="mt-0.5 text-[11px] text-slate-600">{proj.desc}</p>
                </div>
              ))}
            </div>
          </div>
        </div>
      </div>

      {/* Platform & Institutional Metadata */}
      <div className="grid gap-6 md:grid-cols-2">
        <div className="card-surface p-6 space-y-3">
          <h3 className="text-lg font-bold text-slate-900">PresentX Platform</h3>
          <p className="text-sm text-slate-600">
            AI-Powered Smart Attendance &amp; Examination Monitoring System engineered as a full-stack
            desktop and cloud-connected platform for <strong>Institute of Technology &amp; Management, Gwalior</strong>.
          </p>
          <div className="flex flex-wrap gap-2 pt-2">
            <Badge tone="indigo">React 19 + TypeScript</Badge>
            <Badge tone="sky">Electron Desktop</Badge>
            <Badge tone="emerald">FastAPI Backend</Badge>
            <Badge tone="violet">Python AI Engine</Badge>
            <Badge tone="amber">Supabase PostgreSQL / Auth / Storage / Realtime</Badge>
          </div>
        </div>

        <div className="card-surface p-6 space-y-2 text-sm text-slate-700">
          <h3 className="text-base font-bold text-slate-900 mb-2">Academic Baseline</h3>
          <p><strong>Institute:</strong> Institute of Technology &amp; Management, Gwalior</p>
          <p><strong>Department:</strong> CSE</p>
          <p><strong>Branch / Semester / Batch:</strong> CS • 3rd Semester • Batch D</p>
          <p><strong>Academic Session:</strong> July–December 2026</p>
          <p><strong>Timetable Effective:</strong> 07 September 2026 (Official Source)</p>
          <p><strong>Default Classroom:</strong> CR 304 (Mon P3–P4: NRB 108; Thu P1–P4: NRB 106)</p>
          <p><strong>Timezone:</strong> Asia/Kolkata</p>
        </div>
      </div>
    </div>
  );
}
