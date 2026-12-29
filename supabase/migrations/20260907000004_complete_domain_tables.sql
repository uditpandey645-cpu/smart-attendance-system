-- =============================================================================
-- PRESENTX - COMPLETE DOMAIN TABLES EXTENSION
-- Migration: 20260907000004_complete_domain_tables.sql
-- Adds the remaining tables required for the full 33-table architecture:
--   institutions, student_enrollments, timetable_versions, activity_types,
--   attendance_corrections, attendance_settings, face_profiles,
--   face_recognition_logs, camera_configurations, examination_reviews
-- =============================================================================

-- -----------------------------------------------------------------------------
-- 1. INSTITUTIONS
-- -----------------------------------------------------------------------------
create table if not exists public.institutions (
  id uuid primary key default gen_random_uuid(),
  code text not null unique,
  name text not null,
  short_name text,
  website text,
  city text,
  state text,
  country text not null default 'India',
  timezone text not null default 'Asia/Kolkata',
  is_active boolean not null default true,
  created_at timestamptz not null default timezone('utc', now()),
  updated_at timestamptz not null default timezone('utc', now())
);

create trigger trg_institutions_updated_at
  before update on public.institutions
  for each row execute function public.handle_updated_at();

alter table public.departments
  add column if not exists institution_id uuid references public.institutions(id) on delete set null;

-- -----------------------------------------------------------------------------
-- 2. STUDENT ENROLLMENTS
-- -----------------------------------------------------------------------------
create table if not exists public.student_enrollments (
  id uuid primary key default gen_random_uuid(),
  student_id uuid not null references public.students(id) on delete cascade,
  class_section_id uuid not null references public.class_sections(id) on delete restrict,
  academic_session_id uuid not null references public.academic_sessions(id) on delete restrict,
  subgroup_id uuid references public.student_subgroups(id) on delete set null,
  subject_id uuid references public.subjects(id) on delete cascade,
  enrollment_status text not null default 'enrolled' check (enrollment_status in ('enrolled', 'dropped', 'completed', 'suspended')),
  enrolled_at timestamptz not null default timezone('utc', now()),
  updated_at timestamptz not null default timezone('utc', now()),
  unique (student_id, class_section_id, academic_session_id, subject_id)
);

create index if not exists idx_student_enrollments_student on public.student_enrollments(student_id);
create index if not exists idx_student_enrollments_section on public.student_enrollments(class_section_id);

create trigger trg_student_enrollments_updated_at
  before update on public.student_enrollments
  for each row execute function public.handle_updated_at();

-- -----------------------------------------------------------------------------
-- 3. ACTIVITY TYPES
-- -----------------------------------------------------------------------------
create table if not exists public.activity_types (
  id uuid primary key default gen_random_uuid(),
  code text not null unique,
  name text not null,
  category text not null check (category in ('instructional', 'laboratory', 'project', 'break', 'non_working')),
  default_duration_minutes integer not null default 50 check (default_duration_minutes > 0),
  attendance_enabled_default boolean not null default true,
  requires_subgroup boolean not null default false,
  is_continuous_default boolean not null default false,
  description text,
  created_at timestamptz not null default timezone('utc', now()),
  updated_at timestamptz not null default timezone('utc', now())
);

create trigger trg_activity_types_updated_at
  before update on public.activity_types
  for each row execute function public.handle_updated_at();

-- -----------------------------------------------------------------------------
-- 4. TIMETABLE VERSIONS (Audit/history snapshots so edits preserve history)
-- -----------------------------------------------------------------------------
create table if not exists public.timetable_versions (
  id uuid primary key default gen_random_uuid(),
  timetable_id uuid not null references public.timetable(id) on delete cascade,
  version_number integer not null check (version_number >= 1),
  effective_from date not null,
  effective_to date,
  change_summary text,
  snapshot jsonb not null default '{}'::jsonb,
  created_by uuid references public.profiles(id) on delete set null,
  is_current boolean not null default false,
  created_at timestamptz not null default timezone('utc', now()),
  unique (timetable_id, version_number)
);

create index if not exists idx_timetable_versions_tt on public.timetable_versions(timetable_id, version_number desc);

-- -----------------------------------------------------------------------------
-- 5. ATTENDANCE CORRECTIONS (Immutable trail of manual adjustments)
-- -----------------------------------------------------------------------------
create table if not exists public.attendance_corrections (
  id uuid primary key default gen_random_uuid(),
  attendance_record_id uuid not null references public.attendance_records(id) on delete cascade,
  session_id uuid not null references public.attendance_sessions(id) on delete cascade,
  student_id uuid not null references public.students(id) on delete cascade,
  previous_status text not null,
  new_status text not null check (new_status in ('present', 'absent', 'pending', 'excused', 'manual_present', 'manual_absent')),
  reason text not null,
  corrected_by uuid references public.profiles(id) on delete set null,
  corrected_at timestamptz not null default timezone('utc', now())
);

create index if not exists idx_attendance_corrections_record on public.attendance_corrections(attendance_record_id);
create index if not exists idx_attendance_corrections_student on public.attendance_corrections(student_id);

-- -----------------------------------------------------------------------------
-- 6. ATTENDANCE SETTINGS (Per-section/session configurable automation policy)
-- -----------------------------------------------------------------------------
create table if not exists public.attendance_settings (
  id uuid primary key default gen_random_uuid(),
  class_section_id uuid unique references public.class_sections(id) on delete cascade,
  lecture_duration_minutes integer not null default 50 check (lecture_duration_minutes > 0),
  lab_duration_minutes integer not null default 100 check (lab_duration_minutes > 0),
  observation_interval_minutes integer not null default 5 check (observation_interval_minutes between 1 and 60),
  lecture_expected_observations integer not null default 10 check (lecture_expected_observations >= 1),
  lab_expected_observations integer not null default 20 check (lab_expected_observations >= 1),
  attendance_threshold_percent numeric(5,2) not null default 75.00 check (attendance_threshold_percent between 0 and 100),
  continuous_lab_policy text not null default 'single_session' check (continuous_lab_policy in ('single_session', 'split_periods')),
  auto_create_sessions boolean not null default true,
  allow_manual_corrections boolean not null default true,
  timezone text not null default 'Asia/Kolkata',
  updated_by uuid references public.profiles(id) on delete set null,
  created_at timestamptz not null default timezone('utc', now()),
  updated_at timestamptz not null default timezone('utc', now())
);

create trigger trg_attendance_settings_updated_at
  before update on public.attendance_settings
  for each row execute function public.handle_updated_at();

-- -----------------------------------------------------------------------------
-- 7. FACE PROFILES (Encrypted biometric profile references — restricted access)
-- -----------------------------------------------------------------------------
create table if not exists public.face_profiles (
  id uuid primary key default gen_random_uuid(),
  student_id uuid not null unique references public.students(id) on delete cascade,
  photo_storage_path text not null,
  embedding_storage_path text,
  encryption_algorithm text not null default 'fernet-aes128-cbc-hmac-sha256',
  model_name text,
  model_version text,
  embedding_dimension integer,
  quality_score numeric(5,4),
  consent_granted boolean not null default false,
  consent_granted_at timestamptz,
  is_active boolean not null default true,
  created_by uuid references public.profiles(id) on delete set null,
  created_at timestamptz not null default timezone('utc', now()),
  updated_at timestamptz not null default timezone('utc', now())
);

create index if not exists idx_face_profiles_student on public.face_profiles(student_id);

create trigger trg_face_profiles_updated_at
  before update on public.face_profiles
  for each row execute function public.handle_updated_at();

-- -----------------------------------------------------------------------------
-- 8. FACE RECOGNITION LOGS (Audit trail of AI recognition decisions)
-- -----------------------------------------------------------------------------
create table if not exists public.face_recognition_logs (
  id uuid primary key default gen_random_uuid(),
  session_id uuid references public.attendance_sessions(id) on delete set null,
  observation_id uuid references public.attendance_observations(id) on delete set null,
  camera_id uuid references public.cameras(id) on delete set null,
  matched_student_id uuid references public.students(id) on delete set null,
  is_known boolean not null default false,
  similarity_score numeric(5,4),
  threshold_used numeric(5,4),
  detector_backend text,
  recognizer_backend text,
  image_quality_score numeric(5,4),
  bbox jsonb,
  error_message text,
  created_at timestamptz not null default timezone('utc', now())
);

create index if not exists idx_face_rec_logs_session on public.face_recognition_logs(session_id, created_at desc);
create index if not exists idx_face_rec_logs_student on public.face_recognition_logs(matched_student_id);

-- -----------------------------------------------------------------------------
-- 9. CAMERA CONFIGURATIONS (Per-camera tuning profiles)
-- -----------------------------------------------------------------------------
create table if not exists public.camera_configurations (
  id uuid primary key default gen_random_uuid(),
  camera_id uuid not null unique references public.cameras(id) on delete cascade,
  resolution_width integer not null default 1280,
  resolution_height integer not null default 720,
  target_fps integer not null default 15 check (target_fps between 1 and 60),
  brightness numeric(5,2),
  contrast numeric(5,2),
  auto_reconnect boolean not null default true,
  reconnect_delay_seconds integer not null default 10,
  min_face_size_px integer not null default 48,
  detection_confidence numeric(4,3) not null default 0.600,
  similarity_threshold numeric(4,3) not null default 0.450,
  is_test_mode_allowed boolean not null default true,
  updated_by uuid references public.profiles(id) on delete set null,
  created_at timestamptz not null default timezone('utc', now()),
  updated_at timestamptz not null default timezone('utc', now())
);

create trigger trg_camera_configurations_updated_at
  before update on public.camera_configurations
  for each row execute function public.handle_updated_at();

-- -----------------------------------------------------------------------------
-- 10. EXAMINATION REVIEWS (Faculty human-in-the-loop review records)
-- -----------------------------------------------------------------------------
create table if not exists public.examination_reviews (
  id uuid primary key default gen_random_uuid(),
  alert_id uuid not null references public.examination_alerts(id) on delete cascade,
  exam_session_id uuid not null references public.examination_sessions(id) on delete cascade,
  reviewer_profile_id uuid references public.profiles(id) on delete set null,
  decision text not null check (decision in ('reviewed', 'dismissed', 'flagged_for_followup', 'pending')),
  notes text,
  reviewed_at timestamptz not null default timezone('utc', now())
);

create index if not exists idx_exam_reviews_alert on public.examination_reviews(alert_id);

-- -----------------------------------------------------------------------------
-- ENABLE RLS & POLICIES FOR ALL NEW TABLES
-- -----------------------------------------------------------------------------
alter table public.institutions enable row level security;
alter table public.student_enrollments enable row level security;
alter table public.activity_types enable row level security;
alter table public.timetable_versions enable row level security;
alter table public.attendance_corrections enable row level security;
alter table public.attendance_settings enable row level security;
alter table public.face_profiles enable row level security;
alter table public.face_recognition_logs enable row level security;
alter table public.camera_configurations enable row level security;
alter table public.examination_reviews enable row level security;

-- Reference tables readable by authenticated users; managed by admins
create policy "institutions_read_auth" on public.institutions for select using (auth.uid() is not null);
create policy "institutions_admin_write" on public.institutions for all using (public.is_admin()) with check (public.is_admin());

create policy "activity_types_read_auth" on public.activity_types for select using (auth.uid() is not null);
create policy "activity_types_admin_write" on public.activity_types for all using (public.is_admin()) with check (public.is_admin());

create policy "timetable_versions_read_auth" on public.timetable_versions for select using (auth.uid() is not null);
create policy "timetable_versions_admin_write" on public.timetable_versions for all using (public.is_admin()) with check (public.is_admin());

create policy "attendance_settings_read_auth" on public.attendance_settings for select using (auth.uid() is not null);
create policy "attendance_settings_admin_write" on public.attendance_settings for all using (public.is_admin()) with check (public.is_admin());

-- Enrollments
create policy "student_enrollments_admin_all" on public.student_enrollments for all using (public.is_admin()) with check (public.is_admin());
create policy "student_enrollments_self_select" on public.student_enrollments for select using (student_id = public.current_student_id());
create policy "student_enrollments_faculty_select" on public.student_enrollments for select using (public.is_faculty());

-- Attendance corrections
create policy "att_corrections_admin_all" on public.attendance_corrections for all using (public.is_admin()) with check (public.is_admin());
create policy "att_corrections_faculty_select" on public.attendance_corrections for select using (public.is_faculty());
create policy "att_corrections_student_self" on public.attendance_corrections for select using (student_id = public.current_student_id());

-- Biometric tables STRICTLY restricted (no student access to other biometric data!)
create policy "face_profiles_admin_all" on public.face_profiles for all using (public.is_admin()) with check (public.is_admin());
create policy "face_rec_logs_admin_all" on public.face_recognition_logs for all using (public.is_admin()) with check (public.is_admin());

-- Camera configs
create policy "camera_configs_admin_all" on public.camera_configurations for all using (public.is_admin()) with check (public.is_admin());
create policy "camera_configs_faculty_select" on public.camera_configurations for select using (public.is_faculty());

-- Examination reviews
create policy "exam_reviews_admin_all" on public.examination_reviews for all using (public.is_admin()) with check (public.is_admin());
create policy "exam_reviews_faculty_select" on public.examination_reviews for select using (public.is_faculty());
create policy "exam_reviews_faculty_insert" on public.examination_reviews for insert with check (public.is_faculty() and reviewer_profile_id = auth.uid());

-- Add new live tables to Realtime publication if available
do $$
begin
  if exists (select 1 from pg_publication where pubname = 'supabase_realtime') then
    alter publication supabase_realtime add table public.attendance_corrections;
    alter publication supabase_realtime add table public.examination_reviews;
    alter publication supabase_realtime add table public.timetable_versions;
  end if;
exception
  when duplicate_object then null;
end;
$$;
