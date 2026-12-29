import { createClient, type RealtimeChannel, type SupabaseClient } from "@supabase/supabase-js";

const supabaseUrl = (import.meta.env.VITE_SUPABASE_URL as string | undefined) || "";
const supabasePublicKey =
  (import.meta.env.VITE_SUPABASE_PUBLISHABLE_KEY as string | undefined) ||
  (import.meta.env.VITE_SUPABASE_ANON_KEY as string | undefined) ||
  "";

export const isSupabaseConfigured = Boolean(
  supabaseUrl &&
    !supabaseUrl.includes("YOUR_PROJECT_REF") &&
    supabasePublicKey &&
    !supabasePublicKey.startsWith("YOUR_SUPABASE_"),
);

export const supabase: SupabaseClient | null = isSupabaseConfigured
  ? createClient(supabaseUrl, supabasePublicKey, {
      auth: {
        flowType: "pkce",
        persistSession: true,
        autoRefreshToken: true,
        detectSessionInUrl: true,
      },
    })
  : null;

/**
 * Subscribe to Supabase Realtime Postgres changes with automatic cleanup callback.
 */
export function subscribeToTables(
  channelName: string,
  tables: string[],
  onChange: () => void,
): () => void {
  if (!supabase) return () => undefined;

  let channel: RealtimeChannel = supabase.channel(channelName);
  for (const table of tables) {
    channel = channel.on(
      "postgres_changes",
      { event: "*", schema: "public", table },
      () => onChange(),
    );
  }
  channel.subscribe();

  return () => {
    if (supabase) {
      void supabase.removeChannel(channel);
    }
  };
}
