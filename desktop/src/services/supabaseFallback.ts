/**
 * RLS-enforced Supabase direct data layer used ONLY when `VITE_API_BASE_URL` is
 * not configured in a static web deployment (e.g. Vercel before the FastAPI
 * AI backend container is deployed).
 *
 * Security:
 * - Uses ONLY the signed-in user's Supabase Auth JWT session.
 * - Never accesses service-role keys, encryption keys, or bypasses RLS.
 * - AI/CV endpoints (face embedding extraction, phone detection, OpenCV camera
 *   streams, PDF generation) explicitly require the FastAPI backend.
 */

import { supabase } from "./supabase";

const AI_BACKEND_MSG =
  "This AI/backend feature requires the deployed FastAPI backend. Deploy using Dockerfile/render.yaml and set VITE_API_BASE_URL in Vercel Environment Variables.";

function parseJsonBody(body: BodyInit | null | undefined): Record<string, any> {
  if (!body) return {};
  if (typeof body === "string") {
    try {
      return JSON.parse(body) as Record<string, any>;
    } catch {
      return {};
    }
  }
  return {};
}

function getIstParts(date = new Date()) {
  const parts = new Intl.DateTimeFormat("en-GB", {
    timeZone: "Asia/Kolkata",
    year: "numeric",
    month: "2-digit",
    day: "2-digit",
    weekday: "short",
    hour: "2-digit",
    minute: "2-digit",
    second: "2-digit",
    hour12: false,
  }).formatToParts(date);
  const map: Record<string, string> = {};
  for (const p of parts) map[p.type] = p.value;
  const dayMap: Record<string, number> = { Mon: 1, Tue: 2, Wed: 3, Thu: 4, Fri: 5, Sat: 6, Sun: 7 };
  return {
    dateIso: `${map.year}-${map.month}-${map.day}`,
    dayOfWeek: dayMap[map.weekday] ?? 1,
    timeStr: `${map.hour}:${map.minute}:${map.second}`,
  };
}

function resolveActiveLectureLocal(acts: any[], subgroupCode?: string | null, defaultRoom = "CR 304") {
  const { dayOfWeek, timeStr, dateIso } = getIstParts();
  if (dayOfWeek === 6) {
    return {
      status: "niwd",
      label: "NIWD – NO INSTRUCTIONAL WORKING DAY",
      attendance_enabled: false,
      active_activities: [],
      next_activities: [],
      default_room: defaultRoom,
      date: dateIso,
      local_time: timeStr,
      timezone: "Asia/Kolkata",
    };
  }
  const todayActs = acts
    .filter((a) => Number(a.day_of_week) === dayOfWeek && a.is_active !== false)
    .sort((a, b) => String(a.start_time).localeCompare(String(b.start_time)));

  const matchesSubgroup = (a: any) => !subgroupCode || !a.subgroup_code || a.subgroup_code === subgroupCode;
  const active = todayActs.filter(
    (a) => String(a.start_time) <= timeStr && timeStr < String(a.end_time) && matchesSubgroup(a),
  );
  const next = todayActs.filter((a) => String(a.start_time) > timeStr && matchesSubgroup(a)).slice(0, 2);

  if (active.length === 0) {
    return {
      status: "no_active_lecture",
      label: "No active lecture right now",
      attendance_enabled: false,
      active_activities: [],
      next_activities: next,
      default_room: defaultRoom,
      date: dateIso,
      local_time: timeStr,
      timezone: "Asia/Kolkata",
    };
  }
  if (active[0].activity_type === "lunch") {
    return {
      status: "lunch_break",
      label: active[0].activity_name || "Lunch Break",
      attendance_enabled: false,
      active_activities: active,
      next_activities: next,
      default_room: defaultRoom,
      date: dateIso,
      local_time: timeStr,
      timezone: "Asia/Kolkata",
    };
  }
  return {
    status: "in_progress",
    label: active.map((a) => a.activity_name).join(" / "),
    attendance_enabled: active.some((a) => a.attendance_enabled),
    active_activities: active,
    next_activities: next,
    default_room: defaultRoom,
    date: dateIso,
    local_time: timeStr,
    timezone: "Asia/Kolkata",
  };
}

function escapeCsvCell(val: unknown): string {
  const s = val === null || val === undefined ? "" : String(val);
  return /[",\n\r]/.test(s) ? `"${s.replace(/"/g, '""')}"` : s;
}

function toCsv(headers: string[], rows: unknown[][]): string {
  return [headers.map(escapeCsvCell).join(","), ...rows.map((r) => r.map(escapeCsvCell).join(","))].join("\n");
}

function parseSimpleCsv(text: string): Record<string, string>[] {
  const lines = text.replace(/^\uFEFF/, "").split(/\r?\n/).filter((l) => l.trim());
  if (lines.length < 2) return [];
  const parseLine = (line: string) => {
    const out: string[] = [];
    let cur = "";
    let inQuotes = false;
    for (let i = 0; i < line.length; i++) {
      const ch = line[i];
      if (ch === '"') {
        if (inQuotes && line[i + 1] === '"') {
          cur += '"';
          i++;
        } else {
          inQuotes = !inQuotes;
        }
      } else if (ch === "," && !inQuotes) {
        out.push(cur.trim());
        cur = "";
      } else {
        cur += ch;
      }
    }
    out.push(cur.trim());
    return out;
  };
  const headers = parseLine(lines[0]);
  return lines.slice(1).map((l) => {
    const vals = parseLine(l);
    const obj: Record<string, string> = {};
    headers.forEach((h, idx) => {
      obj[h] = vals[idx] ?? "";
    });
    return obj;
  });
}

function unwrap<T>(data: T | null, error: { message: string } | null): T {
  if (error) throw new Error(error.message);
  return data as T;
}

export async function supabaseFallbackRequest<T = any>(
  rawPath: string,
  options: RequestInit = {},
): Promise<T> {
  if (!supabase) {
    throw new Error("Supabase is not configured.");
  }

  const method = (options.method || "GET").toUpperCase();
  const url = new URL(rawPath, "https://presentx.local");
  const path = url.pathname;
  const q = url.searchParams;
  const body = options.body instanceof FormData ? {} : parseJsonBody(options.body);

  // --- Health / Auth ---
  if (path === "/health" && method === "GET") {
    const { data: deptCheck, error } = await supabase.from("departments").select("id").limit(1);
    return {
      app: "PresentX",
      status: "ok",
      timezone: "Asia/Kolkata",
      server_time: new Date().toISOString(),
      supabase: {
        configured: true,
        reachable: !error,
        schema_ready: !error,
        auth_mode: "direct_rls_web",
        message: error
          ? error.message
          : `Connected directly to Supabase via RLS (${deptCheck ? "schema ready" : "connected"}). Set VITE_API_BASE_URL for FastAPI AI engine.`,
      },
      ai_engine: {
        face_detector_backend: "requires_backend_api",
        face_recognizer: { backend: "requires_backend_api", is_ready: false },
        head_pose_backend: "requires_backend_api",
        biometric_encryption_configured: false,
        exam_video_recording_enabled: false,
      },
      scheduler: { enabled: false, last_status: "requires_backend_api" },
    } as T;
  }

  if (path === "/auth/me" && method === "GET") {
    const { data: userData } = await supabase.auth.getUser();
    if (!userData.user) throw new Error("Not authenticated");
    const { data: prof, error } = await supabase
      .from("profiles")
      .select("id,email,full_name,role,phone")
      .eq("id", userData.user.id)
      .single();
    return unwrap(prof, error) as T;
  }

  // --- Dashboard Summary ---
  if (path === "/dashboard/summary" && method === "GET") {
    const { dateIso, dayOfWeek } = getIstParts();
    const [studentsRes, facultyRes, camerasRes, examRes, sessionsRes, ttRes] = await Promise.all([
      supabase.from("students").select("id,status,subgroup_id"),
      supabase.from("faculty").select("id,status"),
      supabase.from("cameras").select("id,status"),
      supabase.from("examination_sessions").select("id,status").eq("status", "monitoring"),
      supabase
        .from("attendance_sessions")
        .select("id,session_date,subject_code,activity_name,present_count,absent_count,total_enrolled,status")
        .order("session_date", { ascending: false })
        .limit(200),
      supabase.from("timetable").select("*").eq("is_active", true).order("version", { ascending: false }).limit(1),
    ]);

    const students = studentsRes.data ?? [];
    const faculty = facultyRes.data ?? [];
    const cameras = camerasRes.data ?? [];
    const examSessions = examRes.data ?? [];
    const sessions = sessionsRes.data ?? [];
    const tts = ttRes.data ?? [];

    let activeLecture: any = null;
    let todayClasses = 0;
    if (tts[0]) {
      const { data: acts } = await supabase
        .from("timetable_activities")
        .select("*,faculty(full_name),subjects(code,name)")
        .eq("timetable_id", tts[0].id)
        .eq("is_active", true);
      const actList = acts ?? [];
      todayClasses = actList.filter(
        (a: any) => Number(a.day_of_week) === dayOfWeek && a.activity_type !== "lunch" && a.activity_type !== "niwd",
      ).length;
      activeLecture = resolveActiveLectureLocal(actList, null, tts[0].default_room || "CR 304");
    }

    const todaySessions = sessions.filter((s: any) => s.session_date === dateIso);
    const todayPresent = todaySessions.reduce((acc: number, s: any) => acc + Number(s.present_count || 0), 0);
    const todayTotal = todaySessions.reduce((acc: number, s: any) => acc + Number(s.total_enrolled || 0), 0);
    const allPresent = sessions.reduce((acc: number, s: any) => acc + Number(s.present_count || 0), 0);
    const allTotal = sessions.reduce((acc: number, s: any) => acc + Number(s.total_enrolled || 0), 0);

    const subjMap = new Map<string, { present: number; total: number }>();
    const dayMap = new Map<string, { present: number; total: number }>();
    for (const s of sessions as any[]) {
      const sk = s.subject_code || s.activity_name || "Other";
      const sb = subjMap.get(sk) ?? { present: 0, total: 0 };
      sb.present += Number(s.present_count || 0);
      sb.total += Number(s.total_enrolled || 0);
      subjMap.set(sk, sb);

      const dk = s.session_date;
      const db = dayMap.get(dk) ?? { present: 0, total: 0 };
      db.present += Number(s.present_count || 0);
      db.total += Number(s.total_enrolled || 0);
      dayMap.set(dk, db);
    }

    return {
      stats: {
        total_students: students.filter((s: any) => s.status === "active").length,
        total_faculty: faculty.filter((f: any) => f.status === "active").length,
        todays_classes: todayClasses,
        todays_attendance_percent: todayTotal > 0 ? Math.round((todayPresent / todayTotal) * 1000) / 10 : 0,
        average_attendance_percent: allTotal > 0 ? Math.round((allPresent / allTotal) * 1000) / 10 : 0,
        active_cameras: cameras.filter((c: any) => c.status === "online" || c.status === "streaming").length,
        active_exam_sessions: examSessions.length,
      },
      active_lecture: activeLecture,
      charts: {
        subject_wise: [...subjMap.entries()]
          .sort(([a], [b]) => a.localeCompare(b))
          .map(([subject, v]) => ({
            subject,
            percentage: v.total > 0 ? Math.round((v.present / v.total) * 1000) / 10 : 0,
            present: v.present,
            total: v.total,
          })),
        daily_trend: [...dayMap.entries()]
          .sort(([a], [b]) => a.localeCompare(b))
          .slice(-14)
          .map(([date, v]) => ({
            date,
            percentage: v.total > 0 ? Math.round((v.present / v.total) * 1000) / 10 : 0,
            present: v.present,
            total: v.total,
          })),
      },
      recent_sessions: sessions.slice(0, 6),
    } as T;
  }

  // --- Academic Structure ---
  if (path === "/academic/departments") {
    if (method === "GET") {
      const { data, error } = await supabase.from("departments").select("*").order("code", { ascending: true });
      return unwrap(data, error) as T;
    }
    if (method === "POST") {
      const { data, error } = await supabase.from("departments").insert(body).select().single();
      return unwrap(data, error) as T;
    }
  }

  if (path === "/academic/sessions" && method === "GET") {
    const { data, error } = await supabase.from("academic_sessions").select("*").order("start_date", { ascending: false });
    return unwrap(data, error) as T;
  }

  if (path === "/academic/sections" && method === "GET") {
    const { data, error } = await supabase
      .from("class_sections")
      .select("*,departments(code,name),academic_sessions(name,is_current)")
      .order("display_name", { ascending: true });
    return unwrap(data, error) as T;
  }

  if (path === "/academic/subgroups") {
    if (method === "GET") {
      let query = supabase.from("student_subgroups").select("*").order("code", { ascending: true });
      const csId = q.get("class_section_id");
      if (csId) query = query.eq("class_section_id", csId);
      const { data, error } = await query;
      return unwrap(data, error) as T;
    }
    if (method === "POST") {
      const { data, error } = await supabase.from("student_subgroups").insert(body).select().single();
      return unwrap(data, error) as T;
    }
  }

  if (path === "/academic/faculty") {
    if (method === "GET") {
      const { data, error } = await supabase
        .from("faculty")
        .select("*,departments(code,name),subject_faculty(subject_id,role,subjects(code,name))")
        .order("full_name", { ascending: true });
      return unwrap(data, error) as T;
    }
    if (method === "POST") {
      const { data, error } = await supabase.from("faculty").insert(body).select().single();
      return unwrap(data, error) as T;
    }
  }
  const facMatch = path.match(/^\/academic\/faculty\/([^/]+)$/);
  if (facMatch) {
    if (method === "PATCH") {
      const { data, error } = await supabase.from("faculty").update(body).eq("id", facMatch[1]).select().single();
      return unwrap(data, error) as T;
    }
    if (method === "DELETE") {
      const { data, error } = await supabase
        .from("faculty")
        .update({ status: "inactive" })
        .eq("id", facMatch[1])
        .select()
        .single();
      return unwrap(data, error) as T;
    }
  }

  if (path === "/academic/subjects") {
    if (method === "GET") {
      const { data, error } = await supabase
        .from("subjects")
        .select("*,departments(code,name),subject_faculty(id,faculty_id,role,is_primary,faculty(full_name))")
        .order("code", { ascending: true });
      return unwrap(data, error) as T;
    }
    if (method === "POST") {
      const { data, error } = await supabase.from("subjects").insert(body).select().single();
      return unwrap(data, error) as T;
    }
  }

  if (path === "/academic/subject-faculty" && method === "POST") {
    const { data, error } = await supabase.from("subject_faculty").insert(body).select().single();
    return unwrap(data, error) as T;
  }

  // --- Students ---
  if (path === "/students") {
    if (method === "GET") {
      let query = supabase
        .from("students")
        .select(
          "id,profile_id,department_id,class_section_id,subgroup_id,full_name,roll_number,enrollment_number,email,phone,branch,semester,batch,academic_year,photo_storage_path,face_registered,embedding_model,embedding_version,biometric_consent,non_biometric_alternative,status,registration_date,created_at,student_subgroups(id,code,name),departments(code,name),class_sections(display_name,batch,semester,branch)",
        )
        .order("roll_number", { ascending: true });
      const csId = q.get("class_section_id");
      const sgId = q.get("subgroup_id");
      const status = q.get("status");
      if (csId) query = query.eq("class_section_id", csId);
      if (sgId === "unassigned") query = query.is("subgroup_id", null);
      else if (sgId) query = query.eq("subgroup_id", sgId);
      if (status) query = query.eq("status", status);
      const { data, error } = await query;
      let rows = unwrap(data, error) ?? [];
      const search = (q.get("search") || "").trim().toLowerCase();
      if (search) {
        rows = rows.filter(
          (r: any) =>
            (r.full_name || "").toLowerCase().includes(search) ||
            (r.roll_number || "").toLowerCase().includes(search) ||
            (r.enrollment_number || "").toLowerCase().includes(search) ||
            (r.email || "").toLowerCase().includes(search),
        );
      }
      return rows as T;
    }
    if (method === "POST") {
      const payload: Record<string, any> = {
        ...body,
        roll_number: String(body.roll_number || "").trim().toUpperCase(),
        enrollment_number: String(body.enrollment_number || "").trim().toUpperCase(),
      };
      if (payload.biometric_consent) payload.biometric_consent_at = new Date().toISOString();
      const { data, error } = await supabase.from("students").insert(payload).select().single();
      return unwrap(data, error) as T;
    }
  }

  if (path === "/students/subgroups/bulk-assign" && method === "POST") {
    const ids: string[] = body.student_ids || [];
    if (ids.length === 0) throw new Error("No students selected");
    const { data, error } = await supabase
      .from("students")
      .update({ subgroup_id: body.subgroup_id || null })
      .in("id", ids)
      .select("id");
    const updated = unwrap(data, error)?.length ?? 0;
    return { updated, subgroup_id: body.subgroup_id } as T;
  }

  if (path === "/students/import/csv" && method === "POST" && options.body instanceof FormData) {
    const fd = options.body;
    const file = fd.get("file");
    const deptId = String(fd.get("department_id") || "");
    const sectionId = String(fd.get("class_section_id") || "");
    if (!(file instanceof File)) throw new Error("No CSV file provided");
    const text = await file.text();
    const parsed = parseSimpleCsv(text);
    const { data: sgs } = await supabase.from("student_subgroups").select("id,code").eq("class_section_id", sectionId);
    const sgMap = new Map<string, string>();
    for (const sg of sgs ?? []) sgMap.set(String(sg.code).toUpperCase(), sg.id);
    let created = 0;
    const errors: string[] = [];
    for (let i = 0; i < parsed.length; i++) {
      const r = parsed[i];
      const sgCode = (r["Subgroup"] || r["subgroup"] || "").toUpperCase();
      const payload = {
        department_id: deptId,
        class_section_id: sectionId,
        subgroup_id: sgMap.get(sgCode) ?? null,
        full_name: (r["Full Name"] || r["full_name"] || "").trim(),
        roll_number: (r["Roll Number"] || r["roll_number"] || "").trim().toUpperCase(),
        enrollment_number: (r["Enrollment Number"] || r["enrollment_number"] || "").trim().toUpperCase(),
        email: (r["Email"] || r["email"] || "").trim().toLowerCase(),
        branch: (r["Branch"] || r["branch"] || "CS").trim(),
        semester: Number(r["Semester"] || r["semester"] || 3),
        batch: (r["Batch"] || r["batch"] || "D").trim(),
        academic_year: (r["Academic Year"] || r["academic_year"] || "2026-27").trim(),
      };
      if (!payload.full_name || !payload.roll_number || !payload.email) {
        errors.push(`Row ${i + 2}: missing full_name, roll_number, or email`);
        continue;
      }
      const { error } = await supabase.from("students").insert(payload);
      if (error) errors.push(`Row ${i + 2}: ${error.message}`);
      else created++;
    }
    return { created, errors } as T;
  }

  const stuPhotoMatch = path.match(/^\/students\/([^/]+)\/photo$/);
  if (stuPhotoMatch && method === "POST") {
    throw new Error(AI_BACKEND_MSG);
  }

  const stuMatch = path.match(/^\/students\/([^/]+)$/);
  if (stuMatch && method === "PATCH") {
    const { data, error } = await supabase.from("students").update(body).eq("id", stuMatch[1]).select().single();
    return unwrap(data, error) as T;
  }

  // --- Timetable ---
  if (path === "/timetable" && method === "GET") {
    let query = supabase
      .from("timetable")
      .select("*,class_sections(display_name,branch,semester,batch,default_room),academic_sessions(name)")
      .eq("is_active", true)
      .order("version", { ascending: false })
      .limit(1);
    const csId = q.get("class_section_id");
    if (csId) query = query.eq("class_section_id", csId);
    const { data: tts, error } = await query;
    const list = unwrap(tts, error) ?? [];
    if (!list[0]) return { timetable: null, activities: [] } as T;
    const { data: acts, error: actErr } = await supabase
      .from("timetable_activities")
      .select("*,faculty(id,full_name),subjects(id,code,name),student_subgroups(id,code,name)")
      .eq("timetable_id", list[0].id)
      .eq("is_active", true)
      .order("day_of_week", { ascending: true })
      .order("start_time", { ascending: true });
    return { timetable: list[0], activities: unwrap(acts, actErr) ?? [] } as T;
  }

  if (path === "/timetable/active-lecture" && method === "GET") {
    const { data: tts } = await supabase.from("timetable").select("*").eq("is_active", true).order("version", { ascending: false }).limit(1);
    if (!tts?.[0]) return resolveActiveLectureLocal([]) as T;
    const { data: acts } = await supabase
      .from("timetable_activities")
      .select("*,faculty(full_name),subjects(code,name)")
      .eq("timetable_id", tts[0].id)
      .eq("is_active", true);
    const res = resolveActiveLectureLocal(acts ?? [], q.get("subgroup"), tts[0].default_room || "CR 304");
    return { ...res, timetable_name: tts[0].name, effective_from: tts[0].effective_from } as T;
  }

  if (path === "/timetable/activities" && method === "POST") {
    const { data, error } = await supabase.from("timetable_activities").insert(body).select().single();
    return unwrap(data, error) as T;
  }
  const actMatch = path.match(/^\/timetable\/activities\/([^/]+)$/);
  if (actMatch) {
    if (method === "PATCH") {
      const { data, error } = await supabase.from("timetable_activities").update(body).eq("id", actMatch[1]).select().single();
      return unwrap(data, error) as T;
    }
    if (method === "DELETE") {
      const { error } = await supabase.from("timetable_activities").delete().eq("id", actMatch[1]);
      if (error) throw new Error(error.message);
      return { deleted: true, id: actMatch[1] } as T;
    }
  }

  // --- Attendance ---
  if (path === "/attendance/sessions" && method === "GET") {
    let query = supabase
      .from("attendance_sessions")
      .select("*,faculty(full_name),subjects(code,name),cameras(name,classroom,status)")
      .order("scheduled_start", { ascending: false })
      .limit(Number(q.get("limit") || 30));
    const sDate = q.get("session_date");
    const status = q.get("status");
    if (sDate) query = query.eq("session_date", sDate);
    if (status) query = query.eq("status", status);
    const { data, error } = await query;
    return unwrap(data, error) as T;
  }

  const attSessMatch = path.match(/^\/attendance\/sessions\/([^/]+)$/);
  if (attSessMatch && method === "GET") {
    const sid = attSessMatch[1];
    const [{ data: sess, error: sErr }, { data: records, error: rErr }, { data: obs, error: oErr }] =
      await Promise.all([
        supabase
          .from("attendance_sessions")
          .select("*,faculty(full_name),subjects(code,name),cameras(name,classroom,status)")
          .eq("id", sid)
          .single(),
        supabase
          .from("attendance_records")
          .select("*,students(id,full_name,roll_number,enrollment_number,photo_storage_path,student_subgroups(code))")
          .eq("session_id", sid)
          .order("created_at", { ascending: true }),
        supabase
          .from("attendance_observations")
          .select("*")
          .eq("session_id", sid)
          .order("observation_number", { ascending: false }),
      ]);
    return {
      session: unwrap(sess, sErr),
      records: unwrap(records, rErr) ?? [],
      observations: unwrap(obs, oErr) ?? [],
    } as T;
  }

  // --- Examinations ---
  if (path === "/examinations") {
    if (method === "GET") {
      const { data, error } = await supabase
        .from("examinations")
        .select("*,subjects(code,name),faculty(full_name),departments(code,name)")
        .order("exam_date", { ascending: false });
      return unwrap(data, error) as T;
    }
    if (method === "POST") {
      const { data: userData } = await supabase.auth.getUser();
      const { data, error } = await supabase
        .from("examinations")
        .insert({ ...body, created_by: userData.user?.id })
        .select()
        .single();
      return unwrap(data, error) as T;
    }
  }

  if (path === "/examinations/sessions" && method === "GET") {
    const { data, error } = await supabase
      .from("examination_sessions")
      .select("*,examinations(title,exam_type,exam_date,subjects(code,name)),faculty(full_name),cameras(name,classroom,status)")
      .order("created_at", { ascending: false })
      .limit(50);
    return unwrap(data, error) as T;
  }

  if (path === "/examinations/sessions/start" && method === "POST") {
    const { data: exam, error: examErr } = await supabase
      .from("examinations")
      .select("*")
      .eq("id", body.examination_id)
      .single();
    if (examErr || !exam) throw new Error(examErr?.message || "Examination not found");
    const { data: row, error: insErr } = await supabase
      .from("examination_sessions")
      .insert({
        examination_id: exam.id,
        camera_id: body.camera_id ?? null,
        invigilator_id: exam.invigilator_id ?? null,
        classroom: exam.classroom,
        started_at: new Date().toISOString(),
        status: "monitoring",
        video_recording_enabled: false,
        yaw_threshold: body.yaw_threshold ?? 20.0,
        pitch_up_threshold: 18.0,
        pitch_down_threshold: body.pitch_down_threshold ?? 14.0,
        sustained_seconds: body.sustained_seconds ?? 2.0,
        cooldown_seconds: body.cooldown_seconds ?? 12.0,
        is_test_mode: Boolean(body.is_test_mode),
      })
      .select()
      .single();
    const created = unwrap(row, insErr);
    await supabase.from("examinations").update({ status: "active" }).eq("id", exam.id);
    return created as T;
  }

  const examStopMatch = path.match(/^\/examinations\/sessions\/([^/]+)\/stop$/);
  if (examStopMatch && method === "POST") {
    const { data, error } = await supabase
      .from("examination_sessions")
      .update({ status: "completed", ended_at: new Date().toISOString() })
      .eq("id", examStopMatch[1])
      .select()
      .single();
    return unwrap(data, error) as T;
  }

  const examCamIntMatch = path.match(/^\/examinations\/sessions\/([^/]+)\/camera-interrupted$/);
  if (examCamIntMatch && method === "POST") {
    const { data, error } = await supabase
      .from("examination_alerts")
      .insert({
        exam_session_id: examCamIntMatch[1],
        alert_category: "camera_interrupted",
        orientation: "camera_disabled",
        severity: "high",
        confidence: 1.0,
        duration_seconds: 0.0,
        review_status: "pending",
        review_notes: body.reason || "Camera feed disconnected or permission revoked during monitoring.",
      })
      .select()
      .single();
    return unwrap(data, error) as T;
  }

  const examAnalyzeMatch = path.match(/^\/examinations\/sessions\/([^/]+)\/analyze-frame$/);
  if (examAnalyzeMatch && method === "POST") {
    throw new Error(
      "Live AI frame analysis (YuNet head-pose & YOLOv8n phone detection) requires the FastAPI backend. Deploy backend via Dockerfile/render.yaml and set VITE_API_BASE_URL in Vercel.",
    );
  }

  if (path === "/examinations/alerts" && method === "GET") {
    let query = supabase
      .from("examination_alerts")
      .select("*,students(full_name,roll_number),examination_sessions(classroom,examinations(title))")
      .order("occurred_at", { ascending: false })
      .limit(Math.min(500, Number(q.get("limit") || 100)));
    const esId = q.get("exam_session_id");
    const rs = q.get("review_status");
    const sev = q.get("severity");
    if (esId) query = query.eq("exam_session_id", esId);
    if (rs) query = query.eq("review_status", rs);
    if (sev) query = query.eq("severity", sev);
    const { data, error } = await query;
    return unwrap(data, error) as T;
  }

  const alertEvidMatch = path.match(/^\/examinations\/alerts\/([^/]+)\/evidence-url$/);
  if (alertEvidMatch && method === "GET") {
    const { data: rows, error } = await supabase
      .from("examination_alerts")
      .select("id,evidence_storage_path")
      .eq("id", alertEvidMatch[1])
      .limit(1);
    if (error) throw new Error(error.message);
    const storagePath = rows?.[0]?.evidence_storage_path;
    if (!storagePath) throw new Error("No evidence snapshot attached to this alert");
    const { data: signed, error: signErr } = await supabase.storage
      .from("examination-evidence")
      .createSignedUrl(storagePath, 300);
    if (signErr || !signed?.signedUrl) {
      throw new Error(signErr?.message || "Could not create signed evidence URL");
    }
    return { signed_url: signed.signedUrl, expires_in_seconds: 300 } as T;
  }

  const alertReviewMatch = path.match(/^\/examinations\/alerts\/([^/]+)\/review$/);
  if (alertReviewMatch && method === "PATCH") {
    const { data: userData } = await supabase.auth.getUser();
    const { data, error } = await supabase
      .from("examination_alerts")
      .update({
        review_status: body.review_status,
        review_notes: body.review_notes ?? null,
        reviewed_by: userData.user?.id,
        reviewed_at: new Date().toISOString(),
      })
      .eq("id", alertReviewMatch[1])
      .select()
      .single();
    return unwrap(data, error) as T;
  }

  // --- Cameras ---
  if (path === "/cameras") {
    if (method === "GET") {
      const { data, error } = await supabase.from("cameras").select("*").order("classroom", { ascending: true });
      return unwrap(data, error) as T;
    }
    if (method === "POST") {
      const { data, error } = await supabase.from("cameras").insert(body).select().single();
      return unwrap(data, error) as T;
    }
  }
  const camMatch = path.match(/^\/cameras\/([^/]+)$/);
  if (camMatch && method === "PATCH") {
    const { data, error } = await supabase.from("cameras").update(body).eq("id", camMatch[1]).select().single();
    return unwrap(data, error) as T;
  }

  // --- Reports ---
  if (path === "/reports/attendance" && method === "GET") {
    const { data, error } = await supabase
      .from("attendance_records")
      .select(
        "student_id,status,attendance_percentage,students(id,full_name,roll_number,batch,semester,subgroup_id,student_subgroups(code)),attendance_sessions(session_date,subject_code,activity_name)",
      )
      .limit(5000);
    const records = unwrap(data, error) ?? [];
    const dateFrom = q.get("date_from") || "";
    const dateTo = q.get("date_to") || "";
    const subjectCode = q.get("subject_code") || "";
    const subgroupId = q.get("subgroup_id") || "";

    const agg = new Map<string, any>();
    for (const r of records as any[]) {
      const sess = r.attendance_sessions || {};
      const stu = r.students || {};
      const sDate = sess.session_date || "";
      if (dateFrom && sDate < dateFrom) continue;
      if (dateTo && sDate > dateTo) continue;
      if (subjectCode && sess.subject_code !== subjectCode) continue;
      if (subgroupId && stu.subgroup_id !== subgroupId) continue;
      const sid = r.student_id;
      if (!agg.has(sid)) {
        agg.set(sid, {
          student_id: sid,
          full_name: stu.full_name || "Unknown",
          roll_number: stu.roll_number || "",
          subgroup: stu.student_subgroups?.code || "Unassigned",
          batch: stu.batch || "",
          semester: stu.semester || "",
          total_lectures: 0,
          present_lectures: 0,
          absent_lectures: 0,
          pending_lectures: 0,
        });
      }
      const row = agg.get(sid);
      row.total_lectures += 1;
      if (["present", "manual_present", "excused"].includes(r.status)) row.present_lectures += 1;
      else if (["absent", "manual_absent"].includes(r.status)) row.absent_lectures += 1;
      else row.pending_lectures += 1;
    }
    const rows = [...agg.values()]
      .map((row) => {
        const denom = row.present_lectures + row.absent_lectures;
        return {
          ...row,
          attendance_percentage: denom > 0 ? Math.round((row.present_lectures / denom) * 10000) / 100 : 0,
        };
      })
      .sort((a, b) => a.roll_number.localeCompare(b.roll_number));
    return { rows, count: rows.length } as T;
  }

  // --- Notifications, Settings, Audit Logs ---
  if (path === "/notifications" && method === "GET") {
    const { data, error } = await supabase
      .from("notifications")
      .select("*")
      .order("created_at", { ascending: false })
      .limit(50);
    return unwrap(data, error) as T;
  }
  const notifMatch = path.match(/^\/notifications\/([^/]+)\/read$/);
  if (notifMatch && method === "PATCH") {
    const { data, error } = await supabase
      .from("notifications")
      .update({ is_read: true, read_at: new Date().toISOString() })
      .eq("id", notifMatch[1])
      .select()
      .single();
    return unwrap(data, error) as T;
  }

  if (path === "/settings" && method === "GET") {
    const { data, error } = await supabase
      .from("application_settings")
      .select("*")
      .order("category", { ascending: true })
      .order("key", { ascending: true });
    return unwrap(data, error) as T;
  }

  if (path === "/audit-logs" && method === "GET") {
    const { data, error } = await supabase
      .from("audit_logs")
      .select("*")
      .order("created_at", { ascending: false })
      .limit(100);
    return unwrap(data, error) as T;
  }

  throw new Error(AI_BACKEND_MSG);
}

export async function supabaseFallbackDownload(rawPath: string): Promise<Blob> {
  if (!supabase) throw new Error("Supabase is not configured.");
  const url = new URL(rawPath, "https://presentx.local");
  const path = url.pathname;
  const q = url.searchParams;

  if (path === "/students/export/csv") {
    const { data, error } = await supabase
      .from("students")
      .select("full_name,roll_number,enrollment_number,email,branch,semester,batch,academic_year,status,face_registered,student_subgroups(code)")
      .order("roll_number", { ascending: true });
    const rows = unwrap(data, error) ?? [];
    const csv = toCsv(
      ["Full Name", "Roll Number", "Enrollment Number", "Email", "Branch", "Semester", "Batch", "Subgroup", "Academic Year", "Status", "Face Registered"],
      rows.map((r: any) => [
        r.full_name, r.roll_number, r.enrollment_number, r.email, r.branch, r.semester,
        r.batch, r.student_subgroups?.code || "", r.academic_year, r.status, r.face_registered,
      ]),
    );
    return new Blob([csv], { type: "text/csv;charset=utf-8;" });
  }

  if (path === "/reports/attendance/export" && (q.get("fmt") || "csv").toLowerCase() === "csv") {
    const rep = await supabaseFallbackRequest<{ rows: any[] }>(
      `/reports/attendance?${q.toString()}`,
    );
    const csv = toCsv(
      ["Roll Number", "Student Name", "Subgroup", "Total Lectures", "Present", "Absent", "Pending", "Attendance %"],
      rep.rows.map((r) => [
        r.roll_number, r.full_name, r.subgroup, r.total_lectures, r.present_lectures,
        r.absent_lectures, r.pending_lectures, r.attendance_percentage,
      ]),
    );
    return new Blob([csv], { type: "text/csv;charset=utf-8;" });
  }

  const ttExport = path.match(/^\/timetable\/export\/(csv|json)$/i);
  if (ttExport) {
    const fmt = ttExport[1].toLowerCase();
    const res = await supabaseFallbackRequest<{ timetable: any; activities: any[] }>("/timetable");
    if (fmt === "json") {
      return new Blob([JSON.stringify(res, null, 2)], { type: "application/json" });
    }
    const csv = toCsv(
      ["day_of_week", "period_start", "period_end", "start_time", "end_time", "activity_type", "activity_name", "subject_code", "faculty_name", "subgroup_code", "classroom", "is_continuous", "duration_minutes", "attendance_enabled"],
      res.activities.map((a: any) => [
        a.day_of_week, a.period_start, a.period_end, a.start_time, a.end_time, a.activity_type,
        a.activity_name, a.subject_code || "", a.faculty?.full_name || "", a.subgroup_code || "",
        a.classroom || "", a.is_continuous, a.duration_minutes, a.attendance_enabled,
      ]),
    );
    return new Blob([csv], { type: "text/csv;charset=utf-8;" });
  }

  throw new Error(AI_BACKEND_MSG);
}
