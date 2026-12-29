import { create } from "zustand";
import { apiRequest } from "@/services/api";
import { isSupabaseConfigured, supabase } from "@/services/supabase";
import type { UserProfile } from "@/types";

interface AuthState {
  profile: UserProfile | null;
  loading: boolean;
  error: string | null;
  initialized: boolean;
  passwordRecovery: boolean;
  initialize: () => () => void;
  signIn: (email: string, password: string) => Promise<void>;
  signInWithGoogle: () => Promise<void>;
  signUp: (email: string, password: string, fullName: string) => Promise<string>;
  resendConfirmation: (email: string) => Promise<void>;
  resetPassword: (email: string) => Promise<void>;
  updatePassword: (newPassword: string) => Promise<void>;
  updateProfile: (updates: { full_name: string; phone?: string }) => Promise<void>;
  clearPasswordRecovery: () => void;
  signOut: () => Promise<void>;
  clearError: () => void;
}

async function fetchAuthoritativeProfile(): Promise<{ profile: UserProfile | null; error: string | null }> {
  if (!supabase) return { profile: null, error: "Supabase is not configured." };
  try {
    const me = await apiRequest<UserProfile>("/auth/me");
    return { profile: me, error: null };
  } catch {
    // Direct RLS-protected fallback if FastAPI backend is temporarily offline or lacks service role
    const { data: userData } = await supabase.auth.getUser();
    if (!userData.user) return { profile: null, error: "No authenticated user session found." };
    const { data: prof, error } = await supabase
      .from("profiles")
      .select("id,email,full_name,role,phone")
      .eq("id", userData.user.id)
      .single();
    if (error) {
      return { profile: null, error: `Could not load profile: ${error.message}` };
    }
    if (!prof) return { profile: null, error: "Profile record not found in public.profiles." };
    return { profile: prof as UserProfile, error: null };
  }
}

export const useAuthStore = create<AuthState>((set) => ({
  profile: null,
  loading: false,
  error: null,
  initialized: false,
  passwordRecovery: false,

  initialize: () => {
    if (!isSupabaseConfigured || !supabase) {
      set({ initialized: true, loading: false, profile: null });
      return () => undefined;
    }

    let cancelled = false;
    set({ loading: true });

    const bootstrap = async () => {
      try {
        const { data } = await supabase!.auth.getSession();
        if (cancelled) return;
        if (data.session?.access_token) {
          const { profile: me, error: pErr } = await fetchAuthoritativeProfile();
          if (!cancelled) {
            set({ profile: me, initialized: true, loading: false, error: pErr });
          }
        } else {
          set({ profile: null, initialized: true, loading: false });
        }
      } catch (err) {
        if (!cancelled) {
          set({ profile: null, initialized: true, loading: false, error: (err as Error).message });
        }
      }
    };

    void bootstrap();

    const {
      data: { subscription },
    } = supabase.auth.onAuthStateChange((event, session) => {
      if (event === "PASSWORD_RECOVERY") {
        set({ passwordRecovery: true });
        return;
      }
      if (event === "SIGNED_OUT" || !session) {
        set({ profile: null, passwordRecovery: false });
        return;
      }
      if (event === "SIGNED_IN" || event === "TOKEN_REFRESHED" || event === "USER_UPDATED") {
        // Defer profile query to avoid deadlocking the Supabase auth event lock
        window.setTimeout(() => {
          void fetchAuthoritativeProfile().then(({ profile: me, error: pErr }) => {
            if (!cancelled && me) set({ profile: me, error: null });
            else if (!cancelled && pErr) set({ error: pErr });
          });
        }, 0);
      }
    });

    return () => {
      cancelled = true;
      subscription.unsubscribe();
    };
  },

  signIn: async (email, password) => {
    if (!supabase) {
      set({
        error:
          "Supabase is not configured. Add VITE_SUPABASE_URL and VITE_SUPABASE_PUBLISHABLE_KEY to desktop/.env.",
      });
      throw new Error("Supabase is not configured");
    }
    set({ loading: true, error: null });
    const { error } = await supabase.auth.signInWithPassword({ email, password });
    if (error) {
      const msg = error.message.toLowerCase().includes("provider is not enabled")
        ? "Google Sign-In is not enabled yet in Supabase. Enable it in Supabase Dashboard → Authentication → Providers → Google with your Google Cloud Client ID & Secret (or sign in with email & password)."
        : error.message;
      set({ loading: false, error: msg });
      throw new Error(msg);
    }
    const { profile: me, error: pErr } = await fetchAuthoritativeProfile();
    if (!me) {
      const msg = pErr || "Authenticated, but profile record was not found in public.profiles.";
      set({ loading: false, error: msg });
      throw new Error(msg);
    }
    set({ profile: me, loading: false, error: null });
  },

  signInWithGoogle: async () => {
    if (!supabase) {
      set({
        error:
          "Supabase is not configured. Add VITE_SUPABASE_URL and VITE_SUPABASE_PUBLISHABLE_KEY to desktop/.env.",
      });
      throw new Error("Supabase is not configured");
    }
    set({ loading: true, error: null });
    // Pre-check whether Google provider is enabled in Supabase so the app stays on-screen instead of redirecting to raw 400 JSON
    try {
      const supabaseUrl = (import.meta.env.VITE_SUPABASE_URL as string | undefined) || "";
      const pubKey =
        (import.meta.env.VITE_SUPABASE_PUBLISHABLE_KEY as string | undefined) ||
        (import.meta.env.VITE_SUPABASE_ANON_KEY as string | undefined) ||
        "";
      const res = await fetch(`${supabaseUrl.replace(/\/$/, "")}/auth/v1/settings`, {
        headers: { apikey: pubKey },
      });
      if (res.ok) {
        const settings = (await res.json()) as { external?: { google?: boolean } };
        if (settings.external && settings.external.google === false) {
          const msg =
            "Google Sign-In is not enabled yet in your Supabase project. Open Supabase Dashboard → Authentication → Providers → Google, paste your Google Cloud OAuth Client ID & Secret, and turn it ON. You can sign in with email & password right now.";
          set({ loading: false, error: msg });
          throw new Error(msg);
        }
      }
    } catch (err) {
      if ((err as Error).message.includes("Google Sign-In is not enabled")) {
        throw err;
      }
    }
    const { error } = await supabase.auth.signInWithOAuth({
      provider: "google",
      options: {
        redirectTo: window.location.origin,
        queryParams: {
          prompt: "select_account",
        },
      },
    });
    if (error) {
      const msg = error.message.toLowerCase().includes("provider is not enabled")
        ? "Google Sign-In is not enabled yet in Supabase. Enable it in Supabase Dashboard → Authentication → Providers → Google with your Google Cloud Client ID & Secret (or sign in with email & password)."
        : error.message;
      set({ loading: false, error: msg });
      throw new Error(msg);
    }
    // Browser/Electron redirects to Google OAuth consent screen
    set({ loading: false });
  },

  resendConfirmation: async (email) => {
    if (!supabase) throw new Error("Supabase is not configured");
    const { error } = await supabase.auth.resend({
      type: "signup",
      email,
      options: { emailRedirectTo: window.location.origin },
    });
    if (error) throw error;
  },

  signUp: async (email, password, fullName) => {
    if (!supabase) throw new Error("Supabase is not configured");
    set({ loading: true, error: null });
    const { error } = await supabase.auth.signUp({
      email,
      password,
      options: {
        data: { full_name: fullName },
        emailRedirectTo: window.location.origin,
      },
    });
    set({ loading: false });
    if (error) {
      set({ error: error.message });
      throw error;
    }
    return "Account created as Student. Check your email to confirm (if email confirmation is enabled).";
  },

  resetPassword: async (email) => {
    if (!supabase) throw new Error("Supabase is not configured");
    const { error } = await supabase.auth.resetPasswordForEmail(email, {
      redirectTo: window.location.origin,
    });
    if (error) throw error;
  },

  updatePassword: async (newPassword) => {
    if (!supabase) throw new Error("Supabase is not configured");
    const { error } = await supabase.auth.updateUser({ password: newPassword });
    if (error) throw error;
  },

  updateProfile: async (updates) => {
    if (!supabase) throw new Error("Supabase is not configured");
    const { data: userData } = await supabase.auth.getUser();
    if (!userData.user) throw new Error("Not signed in");
    // Only allow editable profile fields — role is strictly database-controlled
    const payload: Record<string, string> = { full_name: updates.full_name.trim() };
    if (updates.phone !== undefined) payload.phone = updates.phone.trim();
    const { error } = await supabase.from("profiles").update(payload).eq("id", userData.user.id);
    if (error) throw error;
    const { profile: me } = await fetchAuthoritativeProfile();
    if (me) set({ profile: me });
  },

  clearPasswordRecovery: () => set({ passwordRecovery: false }),

  signOut: async () => {
    if (supabase) await supabase.auth.signOut();
    set({ profile: null, error: null, passwordRecovery: false });
  },

  clearError: () => set({ error: null }),
}));
