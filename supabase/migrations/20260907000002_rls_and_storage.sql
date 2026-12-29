-- =============================================================================
-- PRESENTX - ROW LEVEL SECURITY (RLS) & PRIVATE STORAGE BUCKETS
-- Migration: 20260907000002_rls_and_storage.sql
-- =============================================================================

-- -----------------------------------------------------------------------------
-- HELPER FUNCTIONS (SECURITY DEFINER to safely read role from profiles)
-- Never trust roles passed from the frontend!
-- -----------------------------------------------------------------------------
create or replace function public.current_user_role()
returns text
language sql
stable
security definer
set search_path = public
as $$
  select role from public.profiles where id = auth.uid() and is_active = true limit 1;
$$;

create or replace function public.is_admin()
returns boolean
language sql
stable
security definer
set search_path = public
as $$
  select coalesce(public.current_user_role() = 'admin', false);
$$;

create or replace function public.is_faculty()
returns boolean
language sql
stable
security definer
set search_path = public
as $$
  select coalesce(public.current_user_role() = 'faculty', false);
$$;

create or replace function public.is_student()
returns boolean
language sql
stable
security definer
set search_path = public
as $$
  select coalesce(public.current_user_role() = 'student', false);
$$;

create or replace function public.current_faculty_id()
returns uuid
language sql
stable
security definer
set search_path = public
as $$
  select id from public.faculty where profile_id = auth.uid() limit 1;
$$;

create or replace function public.current_student_id()
returns uuid
language sql
stable
security definer
set search_path = public
as $$
  select id from public.students where profile_id = auth.uid() limit 1;
$$;

create or replace function public.current_student_section_id()
returns uuid
language sql
stable
security definer
set search_path = public
as $$
  select class_section_id from public.students where profile_id = auth.uid() limit 1;
$$;

-- Prevent non-admins from escalating their own role in profiles
create or replace function public.prevent_role_escalation()
returns trigger
language plpgsql
security definer
set search_path = public
as $$
begin
  if new.role is distinct from old.role and not public.is_admin() then
    -- Allow service_role (where auth.uid() is null and current_user is postgres/service_role)
    if auth.uid() is not null then
      raise exception 'Only administrators may change user roles';
    end if;
  end if;
  return new;
end;
$$;

drop trigger if exists trg_profiles_no_role_escalation on public.profiles;
create trigger trg_profiles_no_role_escalation
  before update on public.profiles
  for each row execute function public.prevent_role_escalation();

-- -----------------------------------------------------------------------------
-- ENABLE RLS ON ALL PROTECTED TABLES
-- -----------------------------------------------------------------------------
alter table public.profiles enable row level security;
alter table public.departments enable row level security;
alter table public.academic_sessions enable row level security;
alter table public.class_sections enable row level security;
alter table public.student_subgroups enable row level security;
alter table public.students enable row level security;
alter table public.faculty enable row level security;
alter table public.subjects enable row level security;
alter table public.subject_faculty enable row level security;
alter table public.timetable enable row level security;
alter table public.timetable_activities enable row level security;
alter table public.cameras enable row level security;
alter table public.attendance_sessions enable row level security;
alter table public.attendance_observations enable row level security;
alter table public.attendance_records enable row level security;
alter table public.attendance_observation_matches enable row level security;
alter table public.examinations enable row level security;
alter table public.examination_sessions enable row level security;
alter table public.examination_alerts enable row level security;
alter table public.notifications enable row level security;
alter table public.application_settings enable row level security;
alter table public.audit_logs enable row level security;
alter table public.timetable_import_logs enable row level security;

-- -----------------------------------------------------------------------------
-- PROFILES POLICIES
-- -----------------------------------------------------------------------------
create policy "profiles_admin_all" on public.profiles
  for all using (public.is_admin()) with check (public.is_admin());

create policy "profiles_self_select" on public.profiles
  for select using (id = auth.uid());

create policy "profiles_self_update" on public.profiles
  for update using (id = auth.uid()) with check (id = auth.uid());

-- -----------------------------------------------------------------------------
-- ACADEMIC STRUCTURE (Readable by authenticated users; managed by admins)
-- -----------------------------------------------------------------------------
create policy "departments_read_auth" on public.departments
  for select using (auth.uid() is not null);
create policy "departments_admin_write" on public.departments
  for all using (public.is_admin()) with check (public.is_admin());

create policy "academic_sessions_read_auth" on public.academic_sessions
  for select using (auth.uid() is not null);
create policy "academic_sessions_admin_write" on public.academic_sessions
  for all using (public.is_admin()) with check (public.is_admin());

create policy "class_sections_read_auth" on public.class_sections
  for select using (auth.uid() is not null);
create policy "class_sections_admin_write" on public.class_sections
  for all using (public.is_admin()) with check (public.is_admin());

create policy "student_subgroups_read_auth" on public.student_subgroups
  for select using (auth.uid() is not null);
create policy "student_subgroups_admin_write" on public.student_subgroups
  for all using (public.is_admin()) with check (public.is_admin());

create policy "subjects_read_auth" on public.subjects
  for select using (auth.uid() is not null);
create policy "subjects_admin_write" on public.subjects
  for all using (public.is_admin()) with check (public.is_admin());

create policy "subject_faculty_read_auth" on public.subject_faculty
  for select using (auth.uid() is not null);
create policy "subject_faculty_admin_write" on public.subject_faculty
  for all using (public.is_admin()) with check (public.is_admin());

create policy "faculty_read_auth" on public.faculty
  for select using (auth.uid() is not null);
create policy "faculty_admin_write" on public.faculty
  for all using (public.is_admin()) with check (public.is_admin());
create policy "faculty_self_update" on public.faculty
  for update using (profile_id = auth.uid()) with check (profile_id = auth.uid());

-- -----------------------------------------------------------------------------
-- STUDENTS POLICIES
-- Admin: full access
-- Faculty: view students in sections of their assigned subjects
-- Student: view ONLY their own student record (no other students' biometric refs)
-- -----------------------------------------------------------------------------
create policy "students_admin_all" on public.students
  for all using (public.is_admin()) with check (public.is_admin());

create policy "students_self_select" on public.students
  for select using (profile_id = auth.uid());

create policy "students_faculty_select" on public.students
  for select using (
    public.is_faculty() and (
      exists (
        select 1 from public.subject_faculty sf
        where sf.faculty_id = public.current_faculty_id()
          and (sf.class_section_id is null or sf.class_section_id = students.class_section_id)
      )
      or exists (
        select 1 from public.timetable_activities ta
        join public.timetable t on t.id = ta.timetable_id
        where ta.faculty_id = public.current_faculty_id()
          and t.class_section_id = students.class_section_id
      )
    )
  );

-- -----------------------------------------------------------------------------
-- TIMETABLE POLICIES
-- -----------------------------------------------------------------------------
create policy "timetable_admin_all" on public.timetable
  for all using (public.is_admin()) with check (public.is_admin());

create policy "timetable_read_auth" on public.timetable
  for select using (
    auth.uid() is not null and (
      public.is_faculty()
      or class_section_id = public.current_student_section_id()
    )
  );

create policy "tt_activities_admin_all" on public.timetable_activities
  for all using (public.is_admin()) with check (public.is_admin());

create policy "tt_activities_read_auth" on public.timetable_activities
  for select using (
    auth.uid() is not null and (
      public.is_faculty()
      or exists (
        select 1 from public.timetable t
        where t.id = timetable_activities.timetable_id
          and t.class_section_id = public.current_student_section_id()
      )
    )
  );

-- -----------------------------------------------------------------------------
-- CAMERAS POLICIES (Admin & Faculty read; Admin write)
-- -----------------------------------------------------------------------------
create policy "cameras_admin_all" on public.cameras
  for all using (public.is_admin()) with check (public.is_admin());

create policy "cameras_faculty_select" on public.cameras
  for select using (public.is_faculty());

-- -----------------------------------------------------------------------------
-- ATTENDANCE POLICIES
-- -----------------------------------------------------------------------------
create policy "att_sessions_admin_all" on public.attendance_sessions
  for all using (public.is_admin()) with check (public.is_admin());

create policy "att_sessions_faculty_select" on public.attendance_sessions
  for select using (
    public.is_faculty() and (
      faculty_id = public.current_faculty_id()
      or exists (
        select 1 from public.subject_faculty sf
        where sf.faculty_id = public.current_faculty_id()
          and sf.subject_id = attendance_sessions.subject_id
      )
    )
  );

create policy "att_sessions_faculty_update" on public.attendance_sessions
  for update using (
    public.is_faculty() and faculty_id = public.current_faculty_id()
  ) with check (
    public.is_faculty() and faculty_id = public.current_faculty_id()
  );

create policy "att_sessions_student_select" on public.attendance_sessions
  for select using (
    public.is_student() and exists (
      select 1 from public.attendance_records ar
      where ar.session_id = attendance_sessions.id
        and ar.student_id = public.current_student_id()
    )
  );

create policy "att_obs_admin_all" on public.attendance_observations
  for all using (public.is_admin()) with check (public.is_admin());

create policy "att_obs_faculty_select" on public.attendance_observations
  for select using (
    public.is_faculty() and exists (
      select 1 from public.attendance_sessions s
      where s.id = attendance_observations.session_id
        and (
          s.faculty_id = public.current_faculty_id()
          or exists (
            select 1 from public.subject_faculty sf
            where sf.faculty_id = public.current_faculty_id()
              and sf.subject_id = s.subject_id
          )
        )
    )
  );

create policy "att_records_admin_all" on public.attendance_records
  for all using (public.is_admin()) with check (public.is_admin());

create policy "att_records_faculty_select" on public.attendance_records
  for select using (
    public.is_faculty() and exists (
      select 1 from public.attendance_sessions s
      where s.id = attendance_records.session_id
        and (
          s.faculty_id = public.current_faculty_id()
          or exists (
            select 1 from public.subject_faculty sf
            where sf.faculty_id = public.current_faculty_id()
              and sf.subject_id = s.subject_id
          )
        )
    )
  );

create policy "att_records_faculty_update" on public.attendance_records
  for update using (
    public.is_faculty() and exists (
      select 1 from public.attendance_sessions s
      where s.id = attendance_records.session_id
        and s.faculty_id = public.current_faculty_id()
    )
  );

create policy "att_records_student_self" on public.attendance_records
  for select using (student_id = public.current_student_id());

create policy "att_obs_matches_admin_all" on public.attendance_observation_matches
  for all using (public.is_admin()) with check (public.is_admin());

create policy "att_obs_matches_student_self" on public.attendance_observation_matches
  for select using (student_id = public.current_student_id());

create policy "att_obs_matches_faculty_select" on public.attendance_observation_matches
  for select using (
    public.is_faculty() and exists (
      select 1 from public.attendance_sessions s
      where s.id = attendance_observation_matches.session_id
        and s.faculty_id = public.current_faculty_id()
    )
  );

-- -----------------------------------------------------------------------------
-- EXAMINATION POLICIES (Separated from attendance)
-- -----------------------------------------------------------------------------
create policy "examinations_admin_all" on public.examinations
  for all using (public.is_admin()) with check (public.is_admin());

create policy "examinations_faculty_select" on public.examinations
  for select using (
    public.is_faculty() and (
      invigilator_id = public.current_faculty_id()
      or exists (
        select 1 from public.subject_faculty sf
        where sf.faculty_id = public.current_faculty_id()
          and sf.subject_id = examinations.subject_id
      )
    )
  );

create policy "exam_sessions_admin_all" on public.examination_sessions
  for all using (public.is_admin()) with check (public.is_admin());

create policy "exam_sessions_faculty_select" on public.examination_sessions
  for select using (
    public.is_faculty() and (
      invigilator_id = public.current_faculty_id()
      or exists (
        select 1 from public.examinations e
        where e.id = examination_sessions.examination_id
          and e.invigilator_id = public.current_faculty_id()
      )
    )
  );

create policy "exam_alerts_admin_all" on public.examination_alerts
  for all using (public.is_admin()) with check (public.is_admin());

create policy "exam_alerts_faculty_access" on public.examination_alerts
  for select using (
    public.is_faculty() and exists (
      select 1 from public.examination_sessions es
      where es.id = examination_alerts.exam_session_id
        and es.invigilator_id = public.current_faculty_id()
    )
  );

create policy "exam_alerts_faculty_update" on public.examination_alerts
  for update using (
    public.is_faculty() and exists (
      select 1 from public.examination_sessions es
      where es.id = examination_alerts.exam_session_id
        and es.invigilator_id = public.current_faculty_id()
    )
  );

-- -----------------------------------------------------------------------------
-- NOTIFICATIONS, SETTINGS, AUDIT LOGS, IMPORT LOGS
-- -----------------------------------------------------------------------------
create policy "notifications_admin_all" on public.notifications
  for all using (public.is_admin()) with check (public.is_admin());

create policy "notifications_user_select" on public.notifications
  for select using (
    recipient_profile_id = auth.uid()
    or (
      recipient_profile_id is null
      and target_role in ('all', public.current_user_role())
    )
  );

create policy "notifications_user_update" on public.notifications
  for update using (recipient_profile_id = auth.uid())
  with check (recipient_profile_id = auth.uid());

create policy "settings_admin_all" on public.application_settings
  for all using (public.is_admin()) with check (public.is_admin());

create policy "settings_read_public" on public.application_settings
  for select using (auth.uid() is not null and is_public = true);

create policy "audit_logs_admin_select" on public.audit_logs
  for select using (public.is_admin());

create policy "audit_logs_admin_insert" on public.audit_logs
  for insert with check (public.is_admin());

create policy "timetable_import_logs_admin_all" on public.timetable_import_logs
  for all using (public.is_admin()) with check (public.is_admin());

-- -----------------------------------------------------------------------------
-- PRIVATE STORAGE BUCKETS
-- All buckets are PRIVATE (public = false) to protect biometric & academic data.
-- -----------------------------------------------------------------------------
insert into storage.buckets (id, name, public, file_size_limit, allowed_mime_types)
values
  ('student-photos', 'student-photos', false, 5242880, array['image/jpeg', 'image/png', 'image/webp']),
  ('face-embeddings', 'face-embeddings', false, 2097152, array['application/octet-stream', 'application/json']),
  ('examination-evidence', 'examination-evidence', false, 10485760, array['image/jpeg', 'image/png', 'image/webp']),
  ('exports', 'exports', false, 26214400, array['text/csv', 'application/pdf', 'application/json']),
  ('application-assets', 'application-assets', false, 10485760, array['image/jpeg', 'image/png', 'image/webp', 'image/svg+xml'])
on conflict (id) do update
  set public = false,
      file_size_limit = excluded.file_size_limit,
      allowed_mime_types = excluded.allowed_mime_types;

-- Storage RLS Policies (strictly private, signed URLs issued by backend)
create policy "storage_student_photos_admin_all" on storage.objects
  for all using (bucket_id = 'student-photos' and public.is_admin())
  with check (bucket_id = 'student-photos' and public.is_admin());

create policy "storage_student_photos_self_read" on storage.objects
  for select using (
    bucket_id = 'student-photos'
    and exists (
      select 1 from public.students s
      where s.profile_id = auth.uid()
        and s.photo_storage_path = storage.objects.name
    )
  );

create policy "storage_face_embeddings_admin_only" on storage.objects
  for all using (bucket_id = 'face-embeddings' and public.is_admin())
  with check (bucket_id = 'face-embeddings' and public.is_admin());

create policy "storage_exam_evidence_admin_all" on storage.objects
  for all using (bucket_id = 'examination-evidence' and public.is_admin())
  with check (bucket_id = 'examination-evidence' and public.is_admin());

create policy "storage_exam_evidence_faculty_read" on storage.objects
  for select using (
    bucket_id = 'examination-evidence' and public.is_faculty()
  );

create policy "storage_exports_admin_all" on storage.objects
  for all using (bucket_id = 'exports' and public.is_admin())
  with check (bucket_id = 'exports' and public.is_admin());

create policy "storage_exports_faculty_read" on storage.objects
  for select using (
    bucket_id = 'exports' and public.is_faculty()
  );

create policy "storage_app_assets_auth_read" on storage.objects
  for select using (
    bucket_id = 'application-assets' and auth.uid() is not null
  );

create policy "storage_app_assets_admin_write" on storage.objects
  for all using (bucket_id = 'application-assets' and public.is_admin())
  with check (bucket_id = 'application-assets' and public.is_admin());
