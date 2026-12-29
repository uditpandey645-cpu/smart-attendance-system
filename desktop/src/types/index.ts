export type UserRole = "admin" | "faculty" | "student";

export interface UserProfile {
  id: string;
  email: string;
  full_name: string;
  role: UserRole;
  phone?: string | null;
  faculty_id?: string | null;
  student_id?: string | null;
  class_section_id?: string | null;
  subgroup_id?: string | null;
  subgroup_code?: string | null;
}

export interface Department {
  id: string;
  code: string;
  name: string;
  institute_name: string;
  hod_name?: string | null;
  description?: string | null;
  is_active: boolean;
}

export interface AcademicSession {
  id: string;
  name: string;
  start_date: string;
  end_date: string;
  timezone: string;
  is_current: boolean;
}

export interface ClassSection {
  id: string;
  department_id: string;
  academic_session_id: string;
  branch: string;
  semester: number;
  batch: string;
  default_room: string;
  display_name: string;
}

export interface Subgroup {
  id: string;
  class_section_id: string;
  code: string;
  name: string;
  description?: string | null;
}

export interface Faculty {
  id: string;
  department_id: string;
  employee_code?: string | null;
  full_name: string;
  designation?: string | null;
  email?: string | null;
  phone?: string | null;
  status: string;
  departments?: { code: string; name: string } | null;
  subject_faculty?: Array<{ subject_id: string; role: string; subjects?: { code: string; name: string } | null }>;
}

export interface Subject {
  id: string;
  department_id: string;
  academic_session_id: string;
  code: string;
  name: string;
  short_name?: string | null;
  semester: number;
  subject_type: string;
  credits?: number | null;
  subject_faculty?: Array<{ id: string; faculty_id: string; role: string; faculty?: { full_name: string } | null }>;
}

export interface Student {
  id: string;
  department_id: string;
  class_section_id: string;
  subgroup_id?: string | null;
  full_name: string;
  roll_number: string;
  enrollment_number: string;
  email: string;
  phone?: string | null;
  branch: string;
  semester: number;
  batch: string;
  academic_year: string;
  photo_storage_path?: string | null;
  face_registered: boolean;
  embedding_model?: string | null;
  biometric_consent: boolean;
  non_biometric_alternative: boolean;
  status: string;
  registration_date: string;
  student_subgroups?: { id: string; code: string; name: string } | null;
  class_sections?: { display_name: string; batch: string; semester: number; branch: string } | null;
}

export interface TimetableActivity {
  id: string;
  timetable_id: string;
  day_of_week: number;
  period_start: number;
  period_end: number;
  start_time: string;
  end_time: string;
  start_time_12h?: string;
  end_time_12h?: string;
  activity_type: "lecture" | "lab" | "pbl" | "lunch" | "niwd" | "other";
  activity_name: string;
  subject_id?: string | null;
  subject_code?: string | null;
  subject_name?: string | null;
  faculty_id?: string | null;
  faculty_name?: string | null;
  subgroup_id?: string | null;
  subgroup_code?: string | null;
  classroom?: string | null;
  continuous_group_key?: string | null;
  is_continuous: boolean;
  duration_minutes: number;
  attendance_enabled: boolean;
  observation_interval_minutes: number;
  expected_observations: number;
  remaining_minutes?: number;
  period_label?: string;
  notes?: string | null;
  faculty?: { id?: string; full_name: string } | null;
  subjects?: { id?: string; code: string; name: string } | null;
}

export interface ActiveLectureResponse {
  status: "in_progress" | "lunch_break" | "niwd" | "no_active_lecture" | "subgroup_not_assigned";
  label: string;
  current_date: string;
  current_day: string;
  day_of_week: number;
  current_time: string;
  current_time_12h: string;
  timezone: string;
  attendance_enabled: boolean;
  remaining_minutes: number;
  default_room: string;
  active_activities: TimetableActivity[];
  next_activity: TimetableActivity | null;
  timetable_name?: string;
  effective_from?: string;
}

export interface AttendanceSession {
  id: string;
  session_date: string;
  activity_name: string;
  subject_code?: string | null;
  activity_type: string;
  classroom: string;
  subgroup_code?: string | null;
  scheduled_start: string;
  scheduled_end: string;
  status: string;
  observation_interval_minutes: number;
  expected_observations: number;
  completed_observations: number;
  valid_observations: number;
  total_enrolled: number;
  present_count: number;
  absent_count: number;
  pending_count: number;
  is_test_mode: boolean;
  faculty?: { full_name: string } | null;
  subjects?: { code: string; name: string } | null;
}

export interface AttendanceRecord {
  id: string;
  session_id: string;
  student_id: string;
  successful_observations: number;
  failed_observations: number;
  valid_observations: number;
  attendance_percentage: number;
  average_confidence?: number | null;
  status: string;
  is_manual_override: boolean;
  override_reason?: string | null;
  students?: {
    id: string;
    full_name: string;
    roll_number: string;
    photo_storage_path?: string | null;
    student_subgroups?: { code: string } | null;
  } | null;
}

export interface CameraDevice {
  id: string;
  name: string;
  device_index?: number | null;
  stream_url?: string | null;
  source_type: string;
  classroom: string;
  resolution_width: number;
  resolution_height: number;
  target_fps: number;
  purpose: string;
  status: string;
  last_seen_at?: string | null;
  last_error?: string | null;
}

export interface Examination {
  id: string;
  title: string;
  exam_type: string;
  exam_date: string;
  start_time: string;
  end_time: string;
  classroom: string;
  status: string;
  subjects?: { code: string; name: string } | null;
  faculty?: { full_name: string } | null;
}

export interface ExamAlert {
  id: string;
  exam_session_id: string;
  alert_category: string;
  severity?: "low" | "medium" | "high";
  object_label?: string | null;
  orientation?: string | null;
  yaw?: number | null;
  pitch?: number | null;
  roll?: number | null;
  duration_seconds?: number | null;
  confidence: number;
  evidence_storage_path?: string | null;
  review_status: string;
  review_notes?: string | null;
  occurred_at: string;
  students?: { full_name: string; roll_number: string } | null;
  examination_sessions?: { classroom: string; examinations?: { title: string } | null } | null;
}

export interface AppNotification {
  id: string;
  category: string;
  severity: "info" | "success" | "warning" | "error";
  title: string;
  message: string;
  link?: string | null;
  is_read: boolean;
  created_at: string;
}
