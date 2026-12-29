// Supabase Edge Function: timetable-now
// Deploy with: supabase functions deploy timetable-now
// Returns the active official ITM Gwalior Batch D timetable slot in Asia/Kolkata.

import { createClient } from "https://esm.sh/@supabase/supabase-js@2";

const corsHeaders = {
  "Access-Control-Allow-Origin": "*",
  "Access-Control-Allow-Headers": "authorization, x-client-info, apikey, content-type",
};

Deno.serve(async (req) => {
  if (req.method === "OPTIONS") {
    return new Response("ok", { headers: corsHeaders });
  }

  try {
    const supabaseUrl = Deno.env.get("SUPABASE_URL") ?? "";
    const authHeader = req.headers.get("Authorization") ?? "";
    const anonKey = Deno.env.get("SUPABASE_ANON_KEY") ?? "";

    const client = createClient(supabaseUrl, anonKey, {
      global: { headers: { Authorization: authHeader } },
    });

    const url = new URL(req.url);
    const subgroup = url.searchParams.get("subgroup");

    // Current time in Asia/Kolkata
    const now = new Date();
    const parts = new Intl.DateTimeFormat("en-GB", {
      timeZone: "Asia/Kolkata",
      weekday: "short",
      hour: "2-digit",
      minute: "2-digit",
      second: "2-digit",
      hour12: false,
    }).formatToParts(now);

    const map: Record<string, string> = {};
    for (const p of parts) map[p.type] = p.value;

    const dayMap: Record<string, number> = {
      Mon: 1,
      Tue: 2,
      Wed: 3,
      Thu: 4,
      Fri: 5,
      Sat: 6,
      Sun: 7,
    };
    const dayOfWeek = dayMap[map.weekday] ?? 1;
    const currentTime = `${map.hour}:${map.minute}:${map.second}`;

    if (dayOfWeek === 6) {
      return new Response(
        JSON.stringify({
          status: "niwd",
          label: "NIWD – NO INSTRUCTIONAL WORKING DAY",
          day_of_week: 6,
          local_time: currentTime,
          timezone: "Asia/Kolkata",
          activities: [],
        }),
        { headers: { ...corsHeaders, "Content-Type": "application/json" } },
      );
    }

    const { data, error } = await client
      .from("timetable_activities")
      .select("*, subjects(code, name), faculty(full_name)")
      .eq("day_of_week", dayOfWeek)
      .eq("is_active", true)
      .lte("start_time", currentTime)
      .gt("end_time", currentTime);

    if (error) throw error;

    const filtered = subgroup
      ? (data ?? []).filter((a) => !a.subgroup_code || a.subgroup_code === subgroup)
      : data ?? [];

    return new Response(
      JSON.stringify({
        status:
          filtered.length === 0
            ? "no_active_lecture"
            : filtered[0].activity_type === "lunch"
            ? "lunch_break"
            : "in_progress",
        day_of_week: dayOfWeek,
        local_time: currentTime,
        timezone: "Asia/Kolkata",
        activities: filtered,
      }),
      { headers: { ...corsHeaders, "Content-Type": "application/json" } },
    );
  } catch (err) {
    return new Response(
      JSON.stringify({ error: (err as Error).message }),
      { status: 500, headers: { ...corsHeaders, "Content-Type": "application/json" } },
    );
  }
});
