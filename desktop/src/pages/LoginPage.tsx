import React, { useState } from "react";
import { AlertTriangle, Lock, Mail, RefreshCw, ShieldCheck, UserPlus } from "lucide-react";
import { useAuthStore } from "@/store/useAuthStore";
import { isSupabaseConfigured } from "@/services/supabase";

function GoogleLogo() {
  return (
    <svg className="h-4 w-4 shrink-0" viewBox="0 0 24 24" aria-hidden="true">
      <path
        fill="#4285F4"
        d="M22.56 12.25c0-.78-.07-1.53-.2-2.25H12v4.26h5.92c-.26 1.37-1.04 2.53-2.21 3.31v2.77h3.57c2.08-1.92 3.28-4.74 3.28-8.09z"
      />
      <path
        fill="#34A853"
        d="M12 23c2.97 0 5.46-.98 7.28-2.66l-3.57-2.77c-.98.66-2.23 1.06-3.71 1.06-2.86 0-5.29-1.93-6.16-4.53H2.18v2.84C3.99 20.53 7.7 23 12 23z"
      />
      <path
        fill="#FBBC05"
        d="M5.84 14.09c-.22-.66-.35-1.36-.35-2.09s.13-1.43.35-2.09V7.07H2.18C1.43 8.55 1 10.22 1 12s.43 3.45 1.18 4.93l3.66-2.84z"
      />
      <path
        fill="#EA4335"
        d="M12 5.38c1.62 0 3.06.56 4.21 1.64l3.15-3.15C17.45 2.09 14.97 1 12 1 7.7 1 3.99 3.47 2.18 7.07l3.66 2.84c.87-2.6 3.3-4.53 6.16-4.53z"
      />
    </svg>
  );
}

export function LoginPage() {
  const { signIn, signInWithGoogle, signUp, resendConfirmation, resetPassword, loading, error, clearError } =
    useAuthStore();
  const [mode, setMode] = useState<"login" | "signup" | "reset">("login");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [fullName, setFullName] = useState("");
  const [notice, setNotice] = useState<string | null>(null);
  const [resending, setResending] = useState(false);

  const isUnconfirmedError = Boolean(error && error.toLowerCase().includes("not confirmed"));

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    clearError();
    setNotice(null);
    try {
      if (mode === "login") {
        await signIn(email.trim(), password);
      } else if (mode === "signup") {
        const msg = await signUp(email.trim(), password, fullName.trim());
        setNotice(msg);
      } else {
        await resetPassword(email.trim());
        setNotice("Password reset link sent to your email address.");
      }
    } catch {
      // error is displayed by store
    }
  };

  const handleGoogleAuth = async () => {
    clearError();
    setNotice(null);
    try {
      await signInWithGoogle();
    } catch {
      // error displayed by store
    }
  };

  const handleResend = async () => {
    if (!email.trim()) {
      setNotice("Enter your email address above first.");
      return;
    }
    setResending(true);
    setNotice(null);
    try {
      await resendConfirmation(email.trim());
      setNotice(`Verification email re-sent to ${email.trim()}. Check your inbox and spam folder.`);
      clearError();
    } catch (err) {
      setNotice((err as Error).message);
    } finally {
      setResending(false);
    }
  };

  return (
    <div className="min-h-screen flex bg-gradient-to-br from-slate-950 via-indigo-950 to-slate-900">
      {/* Left branding panel */}
      <div className="hidden lg:flex lg:w-1/2 flex-col justify-between p-12 text-white">
        <div className="flex items-center gap-3">
          <div className="flex h-11 w-11 items-center justify-center rounded-2xl bg-indigo-500 text-white font-bold text-lg shadow-lg">
            PX
          </div>
          <div>
            <p className="text-xl font-bold tracking-tight">PresentX</p>
            <p className="text-xs text-indigo-200">AI-Powered Academic Intelligence</p>
          </div>
        </div>

        <div className="max-w-md space-y-5">
          <h1 className="text-4xl font-bold leading-tight">
            Smart Attendance &amp; Examination Monitoring Platform
          </h1>
          <p className="text-sm leading-relaxed text-indigo-100/85">
            Automated classroom attendance using deep face recognition, official ITM Gwalior
            timetable scheduling, B1/B2 subgroup lab tracking, and responsible head-pose
            examination monitoring backed by Supabase.
          </p>
          <div className="grid grid-cols-2 gap-3 pt-4">
            <div className="rounded-xl border border-white/10 bg-white/5 p-3.5">
              <p className="text-xs text-indigo-200">Institute</p>
              <p className="mt-1 text-sm font-semibold">ITM Gwalior</p>
            </div>
            <div className="rounded-xl border border-white/10 bg-white/5 p-3.5">
              <p className="text-xs text-indigo-200">Default Section</p>
              <p className="mt-1 text-sm font-semibold">CS • 3rd Sem • Batch D</p>
            </div>
            <div className="rounded-xl border border-white/10 bg-white/5 p-3.5">
              <p className="text-xs text-indigo-200">Session</p>
              <p className="mt-1 text-sm font-semibold">July–December 2026</p>
            </div>
            <div className="rounded-xl border border-white/10 bg-white/5 p-3.5">
              <p className="text-xs text-indigo-200">Security</p>
              <p className="mt-1 text-sm font-semibold">Supabase Auth + Google</p>
            </div>
          </div>
        </div>

        <p className="text-xs text-indigo-200/70">
          Supports @gmail.com, Google OAuth &amp; institutional emails • Asia/Kolkata
        </p>
      </div>

      {/* Right auth card */}
      <div className="flex flex-1 items-center justify-center p-6">
        <div className="w-full max-w-md rounded-3xl bg-white p-8 shadow-2xl">
          <div className="mb-5">
            <h2 className="text-2xl font-bold text-slate-900">
              {mode === "login"
                ? "Sign in to PresentX"
                : mode === "signup"
                ? "Create Account"
                : "Reset Password"}
            </h2>
            <p className="mt-1 text-sm text-slate-500">
              {mode === "login"
                ? "Sign in with Google or any verified Gmail / college email."
                : mode === "signup"
                ? "Register with Gmail or Google. New accounts start as Student."
                : "Receive a password reset email from Supabase Auth."}
            </p>
          </div>

          {!isSupabaseConfigured && (
            <div className="mb-5 flex gap-3 rounded-xl border border-amber-200 bg-amber-50 p-3.5 text-xs text-amber-900">
              <AlertTriangle className="h-4 w-4 shrink-0 mt-0.5 text-amber-600" />
              <div>
                <p className="font-semibold">Supabase configuration required</p>
                <p className="mt-0.5">
                  Copy <code>desktop/.env.example</code> to <code>desktop/.env</code> and set{" "}
                  <code>VITE_SUPABASE_URL</code> and <code>VITE_SUPABASE_PUBLISHABLE_KEY</code>.
                </p>
              </div>
            </div>
          )}

          {/* Google OAuth Button (Login & Registration with verification) */}
          {mode !== "reset" && (
            <>
              <button
                type="button"
                onClick={() => void handleGoogleAuth()}
                disabled={loading || !isSupabaseConfigured}
                className="flex w-full items-center justify-center gap-2.5 rounded-xl border border-slate-200 bg-white px-4 py-2.5 text-sm font-semibold text-slate-700 shadow-sm transition hover:bg-slate-50 disabled:opacity-50"
              >
                <GoogleLogo />
                {mode === "signup" ? "Sign up with Google" : "Continue with Google"}
              </button>

              <div className="my-5 flex items-center gap-3">
                <div className="h-px flex-1 bg-slate-200" />
                <span className="text-[11px] font-medium uppercase tracking-wider text-slate-400">
                  or with email
                </span>
                <div className="h-px flex-1 bg-slate-200" />
              </div>
            </>
          )}

          {error && (
            <div className="mb-4 rounded-xl border border-rose-200 bg-rose-50 px-3.5 py-2.5 text-xs text-rose-700 space-y-2">
              <p>{error}</p>
              {isUnconfirmedError && (
                <button
                  type="button"
                  onClick={() => void handleResend()}
                  disabled={resending}
                  className="inline-flex items-center gap-1.5 font-semibold text-indigo-700 hover:underline"
                >
                  <RefreshCw className={`h-3.5 w-3.5 ${resending ? "animate-spin" : ""}`} />
                  {resending ? "Sending..." : "Resend verification email"}
                </button>
              )}
            </div>
          )}

          {notice && (
            <div className="mb-4 rounded-xl border border-emerald-200 bg-emerald-50 px-3.5 py-2.5 text-xs text-emerald-700">
              {notice}
            </div>
          )}

          <form onSubmit={handleSubmit} className="space-y-4">
            {mode === "signup" && (
              <div>
                <label className="mb-1.5 block text-xs font-medium text-slate-700">Full Name</label>
                <div className="relative">
                  <UserPlus className="absolute left-3 top-2.5 h-4 w-4 text-slate-400" />
                  <input
                    className="input-field pl-9"
                    value={fullName}
                    onChange={(e) => setFullName(e.target.value)}
                    placeholder="Enter your full name"
                    required
                  />
                </div>
              </div>
            )}

            <div>
              <label className="mb-1.5 block text-xs font-medium text-slate-700">
                Email Address (@gmail.com or college mail)
              </label>
              <div className="relative">
                <Mail className="absolute left-3 top-2.5 h-4 w-4 text-slate-400" />
                <input
                  type="email"
                  className="input-field pl-9"
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  placeholder="you@gmail.com"
                  required
                />
              </div>
            </div>

            {mode !== "reset" && (
              <div>
                <label className="mb-1.5 block text-xs font-medium text-slate-700">Password</label>
                <div className="relative">
                  <Lock className="absolute left-3 top-2.5 h-4 w-4 text-slate-400" />
                  <input
                    type="password"
                    className="input-field pl-9"
                    value={password}
                    onChange={(e) => setPassword(e.target.value)}
                    placeholder="••••••••••"
                    minLength={6}
                    required
                  />
                </div>
              </div>
            )}

            <button
              type="submit"
              disabled={loading || !isSupabaseConfigured}
              className="btn-primary w-full py-2.5"
            >
              <ShieldCheck className="h-4 w-4" />
              {loading
                ? "Please wait..."
                : mode === "login"
                ? "Sign In"
                : mode === "signup"
                ? "Create Account"
                : "Send Reset Email"}
            </button>
          </form>

          <div className="mt-5 flex items-center justify-between text-xs text-slate-500">
            {mode !== "login" ? (
              <button onClick={() => setMode("login")} className="font-medium text-indigo-600 hover:underline">
                ← Back to sign in
              </button>
            ) : (
              <button onClick={() => setMode("signup")} className="font-medium text-indigo-600 hover:underline">
                Register with email
              </button>
            )}
            {mode === "login" && (
              <button onClick={() => setMode("reset")} className="hover:text-slate-800 hover:underline">
                Forgot password?
              </button>
            )}
          </div>
        </div>
      </div>
    </div>
  );
}
