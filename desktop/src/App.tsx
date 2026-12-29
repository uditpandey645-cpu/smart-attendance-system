import React, { Suspense, lazy, useEffect } from "react";
import { HashRouter, Navigate, Route, Routes, useLocation } from "react-router-dom";
import { useAuthStore } from "@/store/useAuthStore";
import { AppLayout } from "@/layouts/AppLayout";
import { PasswordRecoveryScreen, ProtectedRoute, RoleRoute } from "@/components/auth/RouteGuards";
import { LoginPage } from "@/pages/LoginPage";

// Lazy-loaded route bundles for fast initial load and instant subsequent navigation
const DashboardPage = lazy(() => import("@/pages/DashboardPage").then((m) => ({ default: m.DashboardPage })));
const StudentsPage = lazy(() => import("@/pages/StudentsPage").then((m) => ({ default: m.StudentsPage })));
const FacultyPage = lazy(() => import("@/pages/AcademicPages").then((m) => ({ default: m.FacultyPage })));
const DepartmentsPage = lazy(() => import("@/pages/AcademicPages").then((m) => ({ default: m.DepartmentsPage })));
const SubjectsPage = lazy(() => import("@/pages/AcademicPages").then((m) => ({ default: m.SubjectsPage })));
const TimetablePage = lazy(() => import("@/pages/TimetablePage").then((m) => ({ default: m.TimetablePage })));
const SmartAttendancePage = lazy(() => import("@/pages/SmartAttendancePage").then((m) => ({ default: m.SmartAttendancePage })));
const ExaminationPage = lazy(() => import("@/pages/ExaminationPage").then((m) => ({ default: m.ExaminationPage })));
const ExamReportsPage = lazy(() => import("@/pages/ExaminationPage").then((m) => ({ default: m.ExamReportsPage })));
const ReportsPage = lazy(() => import("@/pages/ReportsPage").then((m) => ({ default: m.ReportsPage })));
const CamerasPage = lazy(() => import("@/pages/CamerasPage").then((m) => ({ default: m.CamerasPage })));
const NotificationsPage = lazy(() => import("@/pages/NotificationsSettingsDevPages").then((m) => ({ default: m.NotificationsPage })));
const SettingsPage = lazy(() => import("@/pages/NotificationsSettingsDevPages").then((m) => ({ default: m.SettingsPage })));
const DeveloperPage = lazy(() => import("@/pages/NotificationsSettingsDevPages").then((m) => ({ default: m.DeveloperPage })));

function PageSkeleton() {
  return (
    <div className="space-y-4 animate-pulse">
      <div className="h-8 w-60 rounded-xl bg-slate-200/80" />
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <div className="h-24 rounded-2xl bg-slate-200/70" />
        <div className="h-24 rounded-2xl bg-slate-200/70" />
        <div className="h-24 rounded-2xl bg-slate-200/70" />
        <div className="h-24 rounded-2xl bg-slate-200/70" />
      </div>
      <div className="h-64 rounded-2xl bg-slate-200/60" />
    </div>
  );
}

function LoginRoute() {
  const { profile, initialized, passwordRecovery } = useAuthStore();
  const location = useLocation();
  const from = (location.state as { from?: string } | null)?.from || "/";

  if (!initialized) {
    return (
      <div className="flex h-screen items-center justify-center bg-slate-50">
        <div className="text-center">
          <div className="mx-auto h-10 w-10 animate-spin rounded-full border-4 border-indigo-200 border-t-indigo-600" />
          <p className="mt-3 text-sm font-medium text-slate-600">Initializing PresentX...</p>
        </div>
      </div>
    );
  }

  if (passwordRecovery) {
    return <PasswordRecoveryScreen />;
  }

  if (profile) {
    return <Navigate to={from === "/login" ? "/" : from} replace />;
  }

  return <LoginPage />;
}

function AppRoutes() {
  const initialize = useAuthStore((s) => s.initialize);

  useEffect(() => {
    const cleanup = initialize();
    return () => cleanup();
  }, [initialize]);

  return (
    <Suspense fallback={<div className="p-6"><PageSkeleton /></div>}>
      <Routes>
        <Route path="/login" element={<LoginRoute />} />
        <Route
          element={
            <ProtectedRoute>
              <AppLayout />
            </ProtectedRoute>
          }
        >
          <Route path="/" element={<Suspense fallback={<PageSkeleton />}><DashboardPage /></Suspense>} />
          <Route
            path="/students"
            element={
              <RoleRoute allowedRoles={["admin", "faculty"]}>
                <Suspense fallback={<PageSkeleton />}><StudentsPage /></Suspense>
              </RoleRoute>
            }
          />
          <Route
            path="/faculty"
            element={
              <RoleRoute allowedRoles={["admin", "faculty"]}>
                <Suspense fallback={<PageSkeleton />}><FacultyPage /></Suspense>
              </RoleRoute>
            }
          />
          <Route
            path="/departments"
            element={
              <RoleRoute allowedRoles={["admin", "faculty"]}>
                <Suspense fallback={<PageSkeleton />}><DepartmentsPage /></Suspense>
              </RoleRoute>
            }
          />
          <Route path="/subjects" element={<Suspense fallback={<PageSkeleton />}><SubjectsPage /></Suspense>} />
          <Route path="/timetable" element={<Suspense fallback={<PageSkeleton />}><TimetablePage /></Suspense>} />
          <Route path="/attendance" element={<Suspense fallback={<PageSkeleton />}><SmartAttendancePage /></Suspense>} />
          <Route
            path="/examinations"
            element={
              <RoleRoute allowedRoles={["admin", "faculty"]}>
                <Suspense fallback={<PageSkeleton />}><ExaminationPage /></Suspense>
              </RoleRoute>
            }
          />
          <Route path="/reports" element={<Suspense fallback={<PageSkeleton />}><ReportsPage /></Suspense>} />
          <Route
            path="/exam-reports"
            element={
              <RoleRoute allowedRoles={["admin", "faculty"]}>
                <Suspense fallback={<PageSkeleton />}><ExamReportsPage /></Suspense>
              </RoleRoute>
            }
          />
          <Route
            path="/cameras"
            element={
              <RoleRoute allowedRoles={["admin", "faculty"]}>
                <Suspense fallback={<PageSkeleton />}><CamerasPage /></Suspense>
              </RoleRoute>
            }
          />
          <Route path="/notifications" element={<Suspense fallback={<PageSkeleton />}><NotificationsPage /></Suspense>} />
          <Route path="/settings" element={<Suspense fallback={<PageSkeleton />}><SettingsPage /></Suspense>} />
          <Route path="/developer" element={<Suspense fallback={<PageSkeleton />}><DeveloperPage /></Suspense>} />
          <Route path="*" element={<Navigate to="/" replace />} />
        </Route>
      </Routes>
    </Suspense>
  );
}

export default function App() {
  return (
    <HashRouter>
      <AppRoutes />
    </HashRouter>
  );
}
