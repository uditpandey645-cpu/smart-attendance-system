-- =============================================================================
-- PRESENTX - INITIAL SUPABASE POSTGRESQL SCHEMA
-- Migration: 20260907000001_initial_schema.sql
-- Institute: Institute of Technology & Management, Gwalior
-- Timezone: Asia/Kolkata
-- =============================================================================

create extension if not exists "pgcrypto";
create extension if not exists "uuid-ossp";

-- -----------------------------------------------------------------------------
-- UTILITY TRIGGER: updated_at
-- -----------------------------------------------------------------------------
create or replace function public.handle_updated_at()
returns trigger
language plpgsql
as $$
begin
  new.updated_at = timezone('utc', now());
  return new;
end;
$$;

-- -----------------------------------------------------------------------------
-- 1. PROFILES (Linked 1:1 with auth.users)
-- -----------------------------------------------------------------------------
create table if not exists public.profiles (
  id uuid primary key references auth.users(id) on delete cascade,
  email text not null unique,
  full_name text not null,
  role text not null check (role in ('admin', 'faculty', 'student')),
  phone text,
  avatar_storage_path text,
  is_active boolean not null default true,
  metadata jsonb not null default '{}'::jsonb,
  created_at timestamptz not null default timezone('utc', now()),
  updated_at timestamptz not null default timezone('utc', now())
);

create index if not exists idx_profiles_role on public.profiles(role);
create index if not exists idx_profiles_email on public.profiles(lower(email));

create trigger trg_profiles_updated_at
  before update on public.profiles
  for each row execute function public.handle_updated_at();

-- -----------------------------------------------------------------------------
-- 2. DEPARTMENTS
-- -----------------------------------------------------------------------------
create table if not exists public.departments (
  id uuid primary key default gen_random_uuid(),
  code text not null unique,
  name text not null,
  institute_name text not null default 'Institute of Technology & Management, Gwalior',
  hod_name text,
  description text,
  is_active boolean not null default true,
  created_at timestamptz not null default timezone('utc', now()),
  updated_at timestamptz not null default timezone('utc', now())
);

create trigger trg_departments_updated_at
  before update on public.departments
  for each row execute function public.handle_updated_at();

-- -----------------------------------------------------------------------------
-- 3. ACADEMIC SESSIONS
-- -----------------------------------------------------------------------------
create table if not exists public.academic_sessions (
  id uuid primary key default gen_random_uuid(),
  name text not null unique,
  start_date date not null,
  end_date date not null,
  timezone text not null default 'Asia/Kolkata',
  is_current boolean not null default false,
  is_active boolean not null default true,
  created_at timestamptz not null default timezone('utc', now()),
  updated_at timestamptz not null default timezone('utc', now()),
  check (end_date > start_date)
);

create trigger trg_academic_sessions_updated_at
  before update on public.academic_sessions
  for each row execute function public.handle_updated_at();

-- -----------------------------------------------------------------------------
-- 4. CLASS SECTIONS (Branch + Semester + Batch)
-- -----------------------------------------------------------------------------
create table if not exists public.class_sections (
  id uuid primary key default gen_random_uuid(),
  department_id uuid not null references public.departments(id) on delete restrict,
  academic_session_id uuid not null references public.academic_sessions(id) on delete restrict,
  branch text not null,
  semester integer not null check (semester between 1 and 12),
  batch text not null,
  default_room text not null default 'CR 304',
  display_name text not null,
  is_active boolean not null default true,
  created_at timestamptz not null default timezone('utc', now()),
  updated_at timestamptz not null default timezone('utc', now()),
  unique (department_id, academic_session_id, branch, semester, batch)
);

create index if not exists idx_class_sections_lookup
  on public.class_sections(department_id, academic_session_id, branch, semester, batch);

create trigger trg_class_sections_updated_at
  before update on public.class_sections
  for each row execute function public.handle_updated_at();

-- -----------------------------------------------------------------------------
-- 5. STUDENT SUBGROUPS (e.g., B1, B2)
-- -----------------------------------------------------------------------------
create table if not exists public.student_subgroups (
  id uuid primary key default gen_random_uuid(),
  class_section_id uuid not null references public.class_sections(id) on delete cascade,
  code text not null check (char_length(trim(code)) > 0),
  name text not null,
  description text,
  is_active boolean not null default true,
  created_at timestamptz not null default timezone('utc', now()),
  updated_at timestamptz not null default timezone('utc', now()),
  unique (class_section_id, code)
);

create trigger trg_student_subgroups_updated_at
  before update on public.student_subgroups
  for each row execute function public.handle_updated_at();

-- -----------------------------------------------------------------------------
-- 6. STUDENTS
-- -----------------------------------------------------------------------------
create table if not exists public.students (
  id uuid primary key default gen_random_uuid(),
  profile_id uuid unique references public.profiles(id) on delete set null,
  department_id uuid not null references public.departments(id) on delete restrict,
  class_section_id uuid not null references public.class_sections(id) on delete restrict,
  subgroup_id uuid references public.student_subgroups(id) on delete set null,
  full_name text not null,
  roll_number text not null unique,
  enrollment_number text not null unique,
  email text not null unique,
  phone text,
  branch text not null,
  semester integer not null check (semester between 1 and 12),
  batch text not null,
  academic_year text not null,
  photo_storage_path text,
  embedding_storage_path text,
  embedding_model text,
  embedding_dimension integer,
  embedding_version integer not null default 0,
  face_registered boolean not null default false,
  biometric_consent boolean not null default false,
  biometric_consent_at timestamptz,
  non_biometric_alternative boolean not null default false,
  status text not null default 'active' check (status in ('active', 'inactive', 'graduated', 'suspended')),
  registration_date date not null default current_date,
  created_at timestamptz not null default timezone('utc', now()),
  updated_at timestamptz not null default timezone('utc', now())
);

create index if not exists idx_students_section on public.students(class_section_id);
create index if not exists idx_students_subgroup on public.students(subgroup_id);
create index if not exists idx_students_roll on public.students(upper(roll_number));
create index if not exists idx_students_status on public.students(status);

create trigger trg_students_updated_at
  before update on public.students
  for each row execute function public.handle_updated_at();

-- -----------------------------------------------------------------------------
-- 7. FACULTY
-- -----------------------------------------------------------------------------
create table if not exists public.faculty (
  id uuid primary key default gen_random_uuid(),
  profile_id uuid unique references public.profiles(id) on delete set null,
  department_id uuid not null references public.departments(id) on delete restrict,
  employee_code text unique,
  full_name text not null,
  designation text,
  email text unique,
  phone text,
  status text not null default 'active' check (status in ('active', 'inactive', 'on_leave')),
  created_at timestamptz not null default timezone('utc', now()),
  updated_at timestamptz not null default timezone('utc', now())
);

create index if not exists idx_faculty_department on public.faculty(department_id);

create trigger trg_faculty_updated_at
  before update on public.faculty
  for each row execute function public.handle_updated_at();

-- -----------------------------------------------------------------------------
-- 8. SUBJECTS
-- -----------------------------------------------------------------------------
create table if not exists public.subjects (
  id uuid primary key default gen_random_uuid(),
  department_id uuid not null references public.departments(id) on delete restrict,
  academic_session_id uuid not null references public.academic_sessions(id) on delete restrict,
  code text not null,
  name text not null,
  short_name text,
  semester integer not null check (semester between 1 and 12),
  subject_type text not null default 'theory' check (subject_type in ('theory', 'lab', 'pbl', 'elective')),
  credits integer check (credits >= 0),
  is_active boolean not null default true,
  created_at timestamptz not null default timezone('utc', now()),
  updated_at timestamptz not null default timezone('utc', now()),
  unique (department_id, academic_session_id, code, semester)
);

create index if not exists idx_subjects_code on public.subjects(code);

create trigger trg_subjects_updated_at
  before update on public.subjects
  for each row execute function public.handle_updated_at();

-- -----------------------------------------------------------------------------
-- 9. SUBJECT_FACULTY (Many-to-many mapping)
-- -----------------------------------------------------------------------------
create table if not exists public.subject_faculty (
  id uuid primary key default gen_random_uuid(),
  subject_id uuid not null references public.subjects(id) on delete cascade,
  faculty_id uuid not null references public.faculty(id) on delete cascade,
  class_section_id uuid references public.class_sections(id) on delete cascade,
  role text not null default 'primary' check (role in ('primary', 'co_faculty', 'lab_instructor')),
  is_primary boolean not null default true,
  created_at timestamptz not null default timezone('utc', now()),
  unique (subject_id, faculty_id, class_section_id, role)
);

create index if not exists idx_subject_faculty_faculty on public.subject_faculty(faculty_id);
create index if not exists idx_subject_faculty_subject on public.subject_faculty(subject_id);

-- -----------------------------------------------------------------------------
-- 10. TIMETABLE (Versioned weekly timetables)
-- -----------------------------------------------------------------------------
create table if not exists public.timetable (
  id uuid primary key default gen_random_uuid(),
  class_section_id uuid not null references public.class_sections(id) on delete restrict,
  academic_session_id uuid not null references public.academic_sessions(id) on delete restrict,
  version integer not null default 1,
  name text not null,
  effective_from date not null,
  effective_to date,
  timezone text not null default 'Asia/Kolkata',
  default_room text not null default 'CR 304',
  is_official boolean not null default false,
  is_active boolean not null default true,
  notes text,
  created_by uuid references public.profiles(id) on delete set null,
  created_at timestamptz not null default timezone('utc', now()),
  updated_at timestamptz not null default timezone('utc', now()),
  unique (class_section_id, academic_session_id, version),
  check (effective_to is null or effective_to >= effective_from)
);

create index if not exists idx_timetable_active on public.timetable(class_section_id, is_active, effective_from);

create trigger trg_timetable_updated_at
  before update on public.timetable
  for each row execute function public.handle_updated_at();

-- -----------------------------------------------------------------------------
-- 11. TIMETABLE ACTIVITIES (Individual scheduled entries & parallel subgroups)
-- Note: For labs, subject_id holds the associated subject code mapping,
-- while faculty_id stays NULL until explicitly assigned by an administrator.
-- -----------------------------------------------------------------------------
create table if not exists public.timetable_activities (
  id uuid primary key default gen_random_uuid(),
  timetable_id uuid not null references public.timetable(id) on delete cascade,
  day_of_week integer not null check (day_of_week between 1 and 7), -- 1=Mon ... 6=Sat (NIWD), 7=Sun
  period_start integer not null check (period_start between 0 and 12), -- 0 for lunch or non-instructional
  period_end integer not null check (period_end >= period_start),
  start_time time not null,
  end_time time not null,
  activity_type text not null check (activity_type in ('lecture', 'lab', 'pbl', 'lunch', 'niwd', 'other')),
  activity_name text not null,
  subject_id uuid references public.subjects(id) on delete set null,
  subject_code text,
  faculty_id uuid references public.faculty(id) on delete set null, -- NULL for unassigned labs
  subgroup_id uuid references public.student_subgroups(id) on delete set null,
  subgroup_code text, -- e.g. 'B1', 'B2', or NULL for whole batch
  classroom text, -- explicit room override (NRB 108, NRB 106, CR 304)
  continuous_group_key text, -- shared key for continuous 100-min labs / PBL
  is_continuous boolean not null default false,
  duration_minutes integer not null check (duration_minutes > 0),
  attendance_enabled boolean not null default true,
  observation_interval_minutes integer not null default 5 check (observation_interval_minutes between 1 and 60),
  expected_observations integer not null default 10 check (expected_observations >= 0),
  is_active boolean not null default true,
  notes text,
  created_at timestamptz not null default timezone('utc', now()),
  updated_at timestamptz not null default timezone('utc', now()),
  check (end_time > start_time)
);

create index if not exists idx_tt_activities_lookup
  on public.timetable_activities(timetable_id, day_of_week, start_time, end_time);
create index if not exists idx_tt_activities_group
  on public.timetable_activities(continuous_group_key)
  where continuous_group_key is not null;
create index if not exists idx_tt_activities_faculty on public.timetable_activities(faculty_id);
create index if not exists idx_tt_activities_subgroup on public.timetable_activities(subgroup_id);

create trigger trg_timetable_activities_updated_at
  before update on public.timetable_activities
  for each row execute function public.handle_updated_at();

-- -----------------------------------------------------------------------------
-- 12. CAMERAS
-- -----------------------------------------------------------------------------
create table if not exists public.cameras (
  id uuid primary key default gen_random_uuid(),
  name text not null,
  device_index integer,
  stream_url text,
  source_type text not null default 'usb' check (source_type in ('usb', 'rtsp', 'ip', 'file', 'virtual')),
  classroom text not null,
  resolution_width integer not null default 1280,
  resolution_height integer not null default 720,
  target_fps integer not null default 15,
  purpose text not null default 'both' check (purpose in ('attendance', 'examination', 'both')),
  status text not null default 'offline' check (status in ('online', 'offline', 'streaming', 'error', 'maintenance')),
  last_seen_at timestamptz,
  last_error text,
  is_active boolean not null default true,
  metadata jsonb not null default '{}'::jsonb,
  created_at timestamptz not null default timezone('utc', now()),
  updated_at timestamptz not null default timezone('utc', now())
);

create index if not exists idx_cameras_classroom on public.cameras(classroom);

create trigger trg_cameras_updated_at
  before update on public.cameras
  for each row execute function public.handle_updated_at();

-- -----------------------------------------------------------------------------
-- 13. ATTENDANCE SESSIONS
-- Duplicate prevention: unique per (session_date, timetable_activity_id)
-- and also unique per (session_date, class_section_id, continuous_group_key, subgroup_code)
-- -----------------------------------------------------------------------------
create table if not exists public.attendance_sessions (
  id uuid primary key default gen_random_uuid(),
  session_date date not null,
  class_section_id uuid not null references public.class_sections(id) on delete restrict,
  timetable_id uuid references public.timetable(id) on delete set null,
  timetable_activity_id uuid references public.timetable_activities(id) on delete set null,
  subject_id uuid references public.subjects(id) on delete set null,
  faculty_id uuid references public.faculty(id) on delete set null,
  subgroup_id uuid references public.student_subgroups(id) on delete set null,
  subgroup_code text,
  camera_id uuid references public.cameras(id) on delete set null,
  activity_name text not null,
  subject_code text,
  activity_type text not null check (activity_type in ('lecture', 'lab', 'pbl', 'other')),
  classroom text not null,
  continuous_group_key text,
  scheduled_start timestamptz not null,
  scheduled_end timestamptz not null,
  actual_started_at timestamptz,
  actual_ended_at timestamptz,
  finalized_at timestamptz,
  finalized_by uuid references public.profiles(id) on delete set null,
  status text not null default 'scheduled' check (status in ('scheduled', 'active', 'paused', 'completed', 'finalized', 'cancelled')),
  observation_interval_minutes integer not null default 5 check (observation_interval_minutes between 1 and 60),
  expected_observations integer not null default 10 check (expected_observations >= 1),
  completed_observations integer not null default 0,
  valid_observations integer not null default 0,
  total_enrolled integer not null default 0,
  present_count integer not null default 0,
  absent_count integer not null default 0,
  pending_count integer not null default 0,
  attendance_threshold_percent numeric(5,2) not null default 75.00,
  auto_created boolean not null default false,
  is_test_mode boolean not null default false,
  dedup_key text not null unique,
  notes text,
  created_at timestamptz not null default timezone('utc', now()),
  updated_at timestamptz not null default timezone('utc', now()),
  check (scheduled_end > scheduled_start)
);

create index if not exists idx_att_sessions_date on public.attendance_sessions(session_date);
create index if not exists idx_att_sessions_status on public.attendance_sessions(status);
create index if not exists idx_att_sessions_section on public.attendance_sessions(class_section_id, session_date);
create index if not exists idx_att_sessions_faculty on public.attendance_sessions(faculty_id);

create trigger trg_attendance_sessions_updated_at
  before update on public.attendance_sessions
  for each row execute function public.handle_updated_at();

-- -----------------------------------------------------------------------------
-- 14. ATTENDANCE OBSERVATIONS
-- -----------------------------------------------------------------------------
create table if not exists public.attendance_observations (
  id uuid primary key default gen_random_uuid(),
  session_id uuid not null references public.attendance_sessions(id) on delete cascade,
  observation_number integer not null check (observation_number >= 1),
  scheduled_at timestamptz,
  captured_at timestamptz not null default timezone('utc', now()),
  camera_id uuid references public.cameras(id) on delete set null,
  status text not null default 'valid' check (status in ('valid', 'failed', 'skipped', 'low_quality', 'no_camera')),
  faces_detected integer not null default 0,
  faces_recognized integer not null default 0,
  unknown_faces integer not null default 0,
  average_confidence numeric(5,4),
  image_quality_score numeric(5,4),
  blur_variance numeric(10,2),
  is_test_mode boolean not null default false,
  raw_results jsonb not null default '{}'::jsonb,
  error_message text,
  created_at timestamptz not null default timezone('utc', now()),
  unique (session_id, observation_number)
);

create index if not exists idx_att_obs_session on public.attendance_observations(session_id, observation_number);

-- -----------------------------------------------------------------------------
-- 15. ATTENDANCE RECORDS (Per-student aggregated record per session)
-- -----------------------------------------------------------------------------
create table if not exists public.attendance_records (
  id uuid primary key default gen_random_uuid(),
  session_id uuid not null references public.attendance_sessions(id) on delete cascade,
  student_id uuid not null references public.students(id) on delete cascade,
  successful_observations integer not null default 0,
  failed_observations integer not null default 0,
  valid_observations integer not null default 0,
  attendance_percentage numeric(5,2) not null default 0.00 check (attendance_percentage between 0 and 100),
  average_confidence numeric(5,4),
  status text not null default 'pending' check (status in ('present', 'absent', 'pending', 'excused', 'manual_present', 'manual_absent')),
  is_manual_override boolean not null default false,
  override_reason text,
  override_by uuid references public.profiles(id) on delete set null,
  override_at timestamptz,
  last_detected_at timestamptz,
  created_at timestamptz not null default timezone('utc', now()),
  updated_at timestamptz not null default timezone('utc', now()),
  unique (session_id, student_id)
);

create index if not exists idx_att_records_session on public.attendance_records(session_id);
create index if not exists idx_att_records_student on public.attendance_records(student_id);
create index if not exists idx_att_records_status on public.attendance_records(status);

create trigger trg_attendance_records_updated_at
  before update on public.attendance_records
  for each row execute function public.handle_updated_at();

-- Per-observation student detection log (for exact auditability & no double-counting)
create table if not exists public.attendance_observation_matches (
  id uuid primary key default gen_random_uuid(),
  observation_id uuid not null references public.attendance_observations(id) on delete cascade,
  session_id uuid not null references public.attendance_sessions(id) on delete cascade,
  student_id uuid not null references public.students(id) on delete cascade,
  similarity_score numeric(5,4) not null,
  confidence_score numeric(5,4) not null,
  bbox jsonb,
  created_at timestamptz not null default timezone('utc', now()),
  unique (observation_id, student_id)
);

create index if not exists idx_obs_matches_session_student
  on public.attendance_observation_matches(session_id, student_id);

-- -----------------------------------------------------------------------------
-- 16. EXAMINATIONS
-- -----------------------------------------------------------------------------
create table if not exists public.examinations (
  id uuid primary key default gen_random_uuid(),
  department_id uuid not null references public.departments(id) on delete restrict,
  academic_session_id uuid not null references public.academic_sessions(id) on delete restrict,
  class_section_id uuid references public.class_sections(id) on delete set null,
  subject_id uuid references public.subjects(id) on delete set null,
  invigilator_id uuid references public.faculty(id) on delete set null,
  title text not null,
  exam_type text not null default 'mid_sem' check (exam_type in ('mid_sem', 'end_sem', 'practical', 'quiz', 'internal', 'other')),
  exam_date date not null,
  start_time time not null,
  end_time time not null,
  classroom text not null,
  status text not null default 'scheduled' check (status in ('scheduled', 'active', 'completed', 'cancelled')),
  instructions text,
  created_by uuid references public.profiles(id) on delete set null,
  created_at timestamptz not null default timezone('utc', now()),
  updated_at timestamptz not null default timezone('utc', now()),
  check (end_time > start_time)
);

create index if not exists idx_examinations_date on public.examinations(exam_date);

create trigger trg_examinations_updated_at
  before update on public.examinations
  for each row execute function public.handle_updated_at();

-- -----------------------------------------------------------------------------
-- 17. EXAMINATION SESSIONS
-- -----------------------------------------------------------------------------
create table if not exists public.examination_sessions (
  id uuid primary key default gen_random_uuid(),
  examination_id uuid not null references public.examinations(id) on delete cascade,
  camera_id uuid references public.cameras(id) on delete set null,
  invigilator_id uuid references public.faculty(id) on delete set null,
  classroom text not null,
  started_at timestamptz,
  ended_at timestamptz,
  status text not null default 'scheduled' check (status in ('scheduled', 'monitoring', 'paused', 'completed', 'cancelled')),
  total_students integer not null default 0,
  students_detected integer not null default 0,
  alert_count integer not null default 0,
  video_recording_enabled boolean not null default false, -- disabled by default per privacy policy
  yaw_threshold numeric(5,2) not null default 28.00,
  pitch_up_threshold numeric(5,2) not null default 22.00,
  pitch_down_threshold numeric(5,2) not null default 22.00,
  sustained_seconds numeric(5,2) not null default 4.00,
  cooldown_seconds numeric(6,2) not null default 30.00,
  is_test_mode boolean not null default false,
  created_at timestamptz not null default timezone('utc', now()),
  updated_at timestamptz not null default timezone('utc', now())
);

create index if not exists idx_exam_sessions_exam on public.examination_sessions(examination_id);
create index if not exists idx_exam_sessions_status on public.examination_sessions(status);

create trigger trg_examination_sessions_updated_at
  before update on public.examination_sessions
  for each row execute function public.handle_updated_at();

-- -----------------------------------------------------------------------------
-- 18. EXAMINATION ALERTS (Indicators for faculty review — NOT proof of cheating)
-- -----------------------------------------------------------------------------
create table if not exists public.examination_alerts (
  id uuid primary key default gen_random_uuid(),
  exam_session_id uuid not null references public.examination_sessions(id) on delete cascade,
  student_id uuid references public.students(id) on delete set null,
  alert_category text not null check (alert_category in (
    'sustained_left_orientation',
    'sustained_right_orientation',
    'sustained_upward_orientation',
    'sustained_downward_orientation',
    'face_not_visible',
    'multiple_faces_detected',
    'low_camera_quality'
  )),
  orientation text,
  yaw numeric(6,2),
  pitch numeric(6,2),
  roll numeric(6,2),
  duration_seconds numeric(6,2),
  confidence numeric(5,4) not null default 0.0000,
  evidence_storage_path text,
  review_status text not null default 'pending' check (review_status in ('pending', 'reviewed', 'dismissed', 'flagged_for_followup')),
  reviewed_by uuid references public.profiles(id) on delete set null,
  reviewed_at timestamptz,
  review_notes text,
  occurred_at timestamptz not null default timezone('utc', now()),
  created_at timestamptz not null default timezone('utc', now())
);

create index if not exists idx_exam_alerts_session on public.examination_alerts(exam_session_id, occurred_at desc);
create index if not exists idx_exam_alerts_review_status on public.examination_alerts(review_status);

-- -----------------------------------------------------------------------------
-- 19. NOTIFICATIONS
-- -----------------------------------------------------------------------------
create table if not exists public.notifications (
  id uuid primary key default gen_random_uuid(),
  recipient_profile_id uuid references public.profiles(id) on delete cascade,
  target_role text check (target_role in ('all', 'admin', 'faculty', 'student')),
  category text not null check (category in (
    'attendance_session',
    'attendance_completed',
    'low_attendance',
    'examination_alert',
    'timetable_change',
    'student_registration',
    'camera_status',
    'system'
  )),
  severity text not null default 'info' check (severity in ('info', 'success', 'warning', 'error')),
  title text not null,
  message text not null,
  link text,
  metadata jsonb not null default '{}'::jsonb,
  is_read boolean not null default false,
  read_at timestamptz,
  created_at timestamptz not null default timezone('utc', now())
);

create index if not exists idx_notifications_recipient on public.notifications(recipient_profile_id, is_read, created_at desc);
create index if not exists idx_notifications_role on public.notifications(target_role, created_at desc);

-- -----------------------------------------------------------------------------
-- 20. APPLICATION SETTINGS
-- -----------------------------------------------------------------------------
create table if not exists public.application_settings (
  key text primary key,
  value jsonb not null,
  category text not null default 'general',
  description text,
  is_public boolean not null default false,
  updated_by uuid references public.profiles(id) on delete set null,
  updated_at timestamptz not null default timezone('utc', now())
);

create trigger trg_app_settings_updated_at
  before update on public.application_settings
  for each row execute function public.handle_updated_at();

-- -----------------------------------------------------------------------------
-- 21. AUDIT LOGS
-- -----------------------------------------------------------------------------
create table if not exists public.audit_logs (
  id uuid primary key default gen_random_uuid(),
  actor_profile_id uuid references public.profiles(id) on delete set null,
  actor_email text,
  actor_role text,
  action text not null,
  resource_type text not null,
  resource_id text,
  details jsonb not null default '{}'::jsonb,
  ip_address text,
  created_at timestamptz not null default timezone('utc', now())
);

create index if not exists idx_audit_logs_created on public.audit_logs(created_at desc);
create index if not exists idx_audit_logs_resource on public.audit_logs(resource_type, resource_id);

-- -----------------------------------------------------------------------------
-- 22. TIMETABLE IMPORT HISTORY (for versioned safe timetable replacement)
-- -----------------------------------------------------------------------------
create table if not exists public.timetable_import_logs (
  id uuid primary key default gen_random_uuid(),
  timetable_id uuid references public.timetable(id) on delete set null,
  imported_by uuid references public.profiles(id) on delete set null,
  format text not null check (format in ('csv', 'json', 'seed')),
  filename text,
  rows_processed integer not null default 0,
  rows_created integer not null default 0,
  status text not null check (status in ('validated', 'applied', 'failed')),
  summary jsonb not null default '{}'::jsonb,
  created_at timestamptz not null default timezone('utc', now())
);
