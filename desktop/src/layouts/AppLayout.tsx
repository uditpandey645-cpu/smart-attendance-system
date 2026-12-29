import React, { useEffect, useState } from "react";
import { NavLink, Outlet } from "react-router-dom";
import {
  Bell,
  BookOpen,
  Building2,
  CalendarDays,
  Camera,
  Code2,
  FileBarChart2,
  GraduationCap,
  LayoutDashboard,
  LogOut,
  ScanFace,
  Settings,
  ShieldAlert,
  ShieldCheck,
  Users,
} from "lucide-react";
import { clsx } from "clsx";
import { useAuthStore } from "@/store/useAuthStore";
import { Badge } from "@/components/ui/Primitives";
import { subscribeToTables } from "@/services/supabase";
import { apiRequest } from "@/services/api";

const NAV_ITEMS = [
  { to: "/", label: "Dashboard", icon: LayoutDashboard, roles: ["admin", "faculty", "student"] },
  { to: "/students", label: "Students", icon: Users, roles: ["admin", "faculty"] },
  { to: "/faculty", label: "Faculty", icon: GraduationCap, roles: ["admin", "faculty"] },
  { to: "/departments", label: "Departments", icon: Building2, roles: ["admin", "faculty"] },
  { to: "/subjects", label: "Subjects", icon: BookOpen, roles: ["admin", "faculty", "student"] },
  { to: "/timetable", label: "Timetable", icon: CalendarDays, roles: ["admin", "faculty", "student"] },
  { to: "/attendance", label: "Smart Attendance", icon: ScanFace, roles: ["admin", "faculty", "student"] },
  { to: "/examinations", label: "Examination Monitoring", icon: ShieldAlert, roles: ["admin", "faculty"] },
  { to: "/reports", label: "Attendance Reports", icon: FileBarChart2, roles: ["admin", "faculty", "student"] },
  { to: "/exam-reports", label: "Examination Reports", icon: ShieldCheck, roles: ["admin", "faculty"] },
  { to: "/cameras", label: "Camera Management", icon: Camera, roles: ["admin", "faculty"] },
  { to: "/notifications", label: "Notifications", icon: Bell, roles: ["admin", "faculty", "student"] },
  { to: "/settings", label: "Settings", icon: Settings, roles: ["admin", "faculty", "student"] },
  { to: "/developer", label: "Developer Information", icon: Code2, roles: ["admin", "faculty", "student"] },
];

export function AppLayout() {
  const { profile, signOut } = useAuthStore();
  const [istTime, setIstTime] = useState("");
  const [unreadCount, setUnreadCount] = useState(0);

  useEffect(() => {
    const tick = () => {
      const now = new Date();
      setIstTime(
        new Intl.DateTimeFormat("en-IN", {
          timeZone: "Asia/Kolkata",
          weekday: "short",
          day: "2-digit",
          month: "short",
          hour: "2-digit",
          minute: "2-digit",
          second: "2-digit",
          hour12: true,
        }).format(now),
      );
    };
    tick();
    const id = window.setInterval(tick, 1000);
    return () => window.clearInterval(id);
  }, []);

  useEffect(() => {
    const loadUnread = async () => {
      try {
        const list = await apiRequest<Array<{ is_read: boolean }>>("/notifications");
        setUnreadCount(list.filter((n) => !n.is_read).length);
      } catch {
        // ignore if backend unreachable
      }
    };
    void loadUnread();
    return subscribeToTables("layout-notifications", ["notifications"], () => void loadUnread());
  }, []);

  const role = profile?.role || "student";
  const visibleNav = NAV_ITEMS.filter((n) => n.roles.includes(role));

  return (
    <div className="flex h-screen overflow-hidden bg-[#f4f6fb]">
      {/* Sidebar */}
      <aside className="flex w-64 shrink-0 flex-col border-r border-slate-200 bg-white">
        <div className="flex items-center gap-3 border-b border-slate-100 px-5 py-4">
          <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-gradient-to-br from-indigo-600 to-violet-600 text-white font-bold shadow-md">
            PX
          </div>
          <div className="min-w-0">
            <p className="text-base font-bold tracking-tight text-slate-900">PresentX</p>
            <p className="truncate text-[11px] font-medium text-slate-500">ITM Gwalior • Batch D</p>
          </div>
        </div>

        <nav className="flex-1 overflow-y-auto px-3 py-3 space-y-0.5">
          {visibleNav.map(({ to, label, icon: Icon }) => (
            <NavLink
              key={to}
              to={to}
              end={to === "/"}
              className={({ isActive }) =>
                clsx(
                  "flex items-center gap-3 rounded-xl px-3 py-2 text-sm font-medium transition",
                  isActive
                    ? "bg-indigo-50 text-indigo-700"
                    : "text-slate-600 hover:bg-slate-50 hover:text-slate-900",
                )
              }
            >
              <Icon className="h-4 w-4 shrink-0" />
              <span className="truncate flex-1">{label}</span>
              {to === "/notifications" && unreadCount > 0 && (
                <span className="rounded-full bg-rose-500 px-1.5 py-0.5 text-[10px] font-semibold text-white">
                  {unreadCount}
                </span>
              )}
            </NavLink>
          ))}
        </nav>

        <div className="border-t border-slate-100 p-3">
          <div className="flex items-center justify-between rounded-xl bg-slate-50 px-3 py-2.5">
            <div className="min-w-0">
              <p className="truncate text-xs font-semibold text-slate-900">{profile?.full_name}</p>
              <div className="mt-0.5 flex items-center gap-1.5">
                <Badge tone={role === "admin" ? "indigo" : role === "faculty" ? "emerald" : "sky"}>
                  {role.toUpperCase()}
                </Badge>
                {profile?.subgroup_code && <Badge tone="violet">{profile.subgroup_code}</Badge>}
              </div>
            </div>
            <button
              onClick={() => void signOut()}
              title="Sign Out"
              className="rounded-lg p-1.5 text-slate-500 hover:bg-white hover:text-rose-600"
            >
              <LogOut className="h-4 w-4" />
            </button>
          </div>
        </div>
      </aside>

      {/* Main Content */}
      <div className="flex flex-1 flex-col overflow-hidden">
        <header className="flex h-14 shrink-0 items-center justify-between border-b border-slate-200 bg-white px-6">
          <div className="flex items-center gap-3 text-xs text-slate-500">
            <span className="font-semibold text-slate-800">Institute of Technology &amp; Management, Gwalior</span>
            <span className="text-slate-300">|</span>
            <span>CSE • CS • 3rd Sem • Batch D • July–Dec 2026</span>
          </div>
          <div className="flex items-center gap-3">
            <span className="rounded-lg bg-slate-100 px-3 py-1 text-xs font-medium text-slate-700 tabular-nums">
              {istTime} IST
            </span>
          </div>
        </header>

        <main className="flex-1 overflow-y-auto p-6">
          <Outlet />
        </main>
      </div>
    </div>
  );
}
