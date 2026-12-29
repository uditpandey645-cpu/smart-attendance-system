-- =============================================================================
-- PRESENTX - IDEMPOTENT OFFICIAL TIMETABLE & ACADEMIC SEED
-- Institute: Institute of Technology & Management, Gwalior
-- Department: CSE | Branch: CS | Semester: 3 | Batch: D | Room: CR 304
-- Session: July–December 2026 | Effective: 07 September 2026
-- Source of truth: Official ITM Gwalior Batch-D Time Table
-- =============================================================================

do $$
declare
  v_dept_id uuid;
  v_session_id uuid;
  v_section_id uuid;
  v_b1_id uuid;
  v_b2_id uuid;
  v_tt_id uuid;

  -- Faculty IDs
  v_fac_prabha uuid;
  v_fac_tomar uuid;
  v_fac_rishi uuid;
  v_fac_sapna uuid;
  v_fac_priusha uuid;
  v_fac_smriti uuid;

  -- Subject IDs
  v_sub_es301 uuid;
  v_sub_cs302 uuid;
  v_sub_cs303 uuid;
  v_sub_cs304 uuid;
  v_sub_cs305 uuid;
  v_sub_cs306 uuid;
  v_sub_pbl uuid;
begin
  -- 0. Institution
  insert into public.institutions (code, name, short_name, website, city, state, country, timezone)
  values (
    'ITM-GWL',
    'Institute of Technology & Management, Gwalior',
    'ITM Gwalior',
    'https://www.itmgoi.in',
    'Gwalior',
    'Madhya Pradesh',
    'India',
    'Asia/Kolkata'
  )
  on conflict (code) do update
    set name = excluded.name,
        website = excluded.website;

  -- 0b. Activity Types (Regular lecture, Continuous Labs, PBL, Lunch, NIWD)
  insert into public.activity_types (
    code, name, category, default_duration_minutes, attendance_enabled_default,
    requires_subgroup, is_continuous_default, description
  )
  values
    ('lecture', 'Regular Lecture', 'instructional', 50, true, false, false, 'Standard 50-minute classroom lecture'),
    ('dsa_lab', 'DSA LAB', 'laboratory', 100, true, true, true, 'Continuous 100-min Data Structures lab (associated with CS 303; faculty assigned separately)'),
    ('ec_shannon', 'EC Shannon Block', 'laboratory', 100, true, true, true, 'Continuous 100-min EC Shannon Block lab (associated with CS 304; faculty assigned separately)'),
    ('network_lab', 'Network Lab', 'laboratory', 100, true, true, true, 'Continuous 100-min Network Lab (associated with CS 305; faculty assigned separately)'),
    ('python_lab', 'Python Lab', 'laboratory', 100, true, true, true, 'Continuous 100-min Python Lab (associated with CS 306; faculty assigned separately)'),
    ('pbl', 'Project-Based Learning', 'project', 100, true, false, true, 'Continuous 100-min PBL session'),
    ('lunch', 'Lunch Break', 'break', 30, false, false, false, 'No attendance during lunch (02:20 PM – 02:50 PM)'),
    ('niwd', 'NIWD – No Instructional Working Day', 'non_working', 1439, false, false, false, 'Saturday non-instructional working day')
  on conflict (code) do nothing;

  -- 1. Department
  insert into public.departments (code, name, institute_name, description, institution_id)
  values (
    'CSE',
    'Department of Computer Science & Engineering',
    'Institute of Technology & Management, Gwalior',
    'CSE / AIML / DS / IOT / CYBER / MCA / BCA',
    (select id from public.institutions where code = 'ITM-GWL' limit 1)
  )
  on conflict (code) do update
    set name = excluded.name,
        institute_name = excluded.institute_name,
        institution_id = excluded.institution_id
  returning id into v_dept_id;

  -- 2. Academic Session
  update public.academic_sessions set is_current = false where name <> 'July–December 2026';
  insert into public.academic_sessions (name, start_date, end_date, timezone, is_current, is_active)
  values (
    'July–December 2026',
    '2026-07-01',
    '2026-12-31',
    'Asia/Kolkata',
    true,
    true
  )
  on conflict (name) do update
    set is_current = true,
        timezone = 'Asia/Kolkata'
  returning id into v_session_id;

  -- 3. Class Section (CSE / CS / 3rd Sem / Batch D)
  insert into public.class_sections (
    department_id, academic_session_id, branch, semester, batch, default_room, display_name
  )
  values (
    v_dept_id, v_session_id, 'CS', 3, 'D', 'CR 304', 'CS • 3rd Semester • Batch D'
  )
  on conflict (department_id, academic_session_id, branch, semester, batch) do update
    set default_room = 'CR 304',
        display_name = excluded.display_name
  returning id into v_section_id;

  -- 4. Subgroups B1 and B2
  insert into public.student_subgroups (class_section_id, code, name, description)
  values
    (v_section_id, 'B1', 'Subgroup B1', 'Batch D - Laboratory Subgroup B1'),
    (v_section_id, 'B2', 'Subgroup B2', 'Batch D - Laboratory Subgroup B2')
  on conflict (class_section_id, code) do nothing;

  select id into v_b1_id from public.student_subgroups where class_section_id = v_section_id and code = 'B1';
  select id into v_b2_id from public.student_subgroups where class_section_id = v_section_id and code = 'B2';

  -- 5. Official Faculty Records (NO invented names or emails; employee codes are stable natural keys)
  insert into public.faculty (department_id, employee_code, full_name, designation, status)
  values
    (v_dept_id, 'ITM-FAC-ES301', 'Dr. Prabha Dixit', 'Faculty', 'active'),
    (v_dept_id, 'ITM-FAC-CS302', 'Mr. P. S. Tomar', 'Faculty', 'active'),
    (v_dept_id, 'ITM-FAC-CS303', 'Dr. Rishi Soni', 'Faculty', 'active'),
    (v_dept_id, 'ITM-FAC-CS304', 'Ms. Sapna Rajput', 'Faculty', 'active'),
    (v_dept_id, 'ITM-FAC-CS305', 'Dr. Priusha Narwariya', 'Faculty', 'active'),
    (v_dept_id, 'ITM-FAC-CS306', 'Ms. Smriti Bhadoriya', 'Faculty', 'active')
  on conflict (employee_code) do update
    set full_name = excluded.full_name,
        department_id = excluded.department_id;

  select id into v_fac_prabha from public.faculty where employee_code = 'ITM-FAC-ES301';
  select id into v_fac_tomar from public.faculty where employee_code = 'ITM-FAC-CS302';
  select id into v_fac_rishi from public.faculty where employee_code = 'ITM-FAC-CS303';
  select id into v_fac_sapna from public.faculty where employee_code = 'ITM-FAC-CS304';
  select id into v_fac_priusha from public.faculty where employee_code = 'ITM-FAC-CS305';
  select id into v_fac_smriti from public.faculty where employee_code = 'ITM-FAC-CS306';

  -- 6. Official Subjects (All 7 entries from the official timetable)
  insert into public.subjects (department_id, academic_session_id, code, name, short_name, semester, subject_type)
  values
    (v_dept_id, v_session_id, 'ES 301', 'EEES', 'EEES', 3, 'theory'),
    (v_dept_id, v_session_id, 'CS 302', 'MATHS', 'MATHS', 3, 'theory'),
    (v_dept_id, v_session_id, 'CS 303', 'DS', 'DS', 3, 'theory'),
    (v_dept_id, v_session_id, 'CS 304', 'DCS', 'DCS', 3, 'theory'),
    (v_dept_id, v_session_id, 'CS 305', 'OOPM', 'OOPM', 3, 'theory'),
    (v_dept_id, v_session_id, 'CS 306', 'JAVA', 'JAVA', 3, 'theory'),
    (v_dept_id, v_session_id, 'PBL', 'Project-Based Learning', 'PBL', 3, 'pbl')
  on conflict (department_id, academic_session_id, code, semester) do update
    set name = excluded.name,
        short_name = excluded.short_name,
        subject_type = excluded.subject_type;

  select id into v_sub_es301 from public.subjects where department_id = v_dept_id and academic_session_id = v_session_id and code = 'ES 301' and semester = 3;
  select id into v_sub_cs302 from public.subjects where department_id = v_dept_id and academic_session_id = v_session_id and code = 'CS 302' and semester = 3;
  select id into v_sub_cs303 from public.subjects where department_id = v_dept_id and academic_session_id = v_session_id and code = 'CS 303' and semester = 3;
  select id into v_sub_cs304 from public.subjects where department_id = v_dept_id and academic_session_id = v_session_id and code = 'CS 304' and semester = 3;
  select id into v_sub_cs305 from public.subjects where department_id = v_dept_id and academic_session_id = v_session_id and code = 'CS 305' and semester = 3;
  select id into v_sub_cs306 from public.subjects where department_id = v_dept_id and academic_session_id = v_session_id and code = 'CS 306' and semester = 3;
  select id into v_sub_pbl from public.subjects where department_id = v_dept_id and academic_session_id = v_session_id and code = 'PBL' and semester = 3;

  -- 7. Subject-Faculty Mapping (Theory & PBL only; NOT auto-assigned to labs)
  insert into public.subject_faculty (subject_id, faculty_id, class_section_id, role, is_primary)
  values
    (v_sub_es301, v_fac_prabha, v_section_id, 'primary', true),
    (v_sub_cs302, v_fac_tomar, v_section_id, 'primary', true),
    (v_sub_cs303, v_fac_rishi, v_section_id, 'primary', true),
    (v_sub_cs304, v_fac_sapna, v_section_id, 'primary', true),
    (v_sub_cs305, v_fac_priusha, v_section_id, 'primary', true),
    (v_sub_cs306, v_fac_smriti, v_section_id, 'primary', true),
    (v_sub_pbl, v_fac_smriti, v_section_id, 'primary', true)
  on conflict (subject_id, faculty_id, class_section_id, role) do nothing;

  -- 8. Official Timetable Version 1 (w.e.f. 07 September 2026)
  insert into public.timetable (
    class_section_id, academic_session_id, version, name, effective_from,
    timezone, default_room, is_official, is_active, notes
  )
  values (
    v_section_id,
    v_session_id,
    1,
    'Official ITM Gwalior Timetable - Batch D (CS 3rd Sem)',
    '2026-09-07',
    'Asia/Kolkata',
    'CR 304',
    true,
    true,
    'Seeded from official ITM Gwalior Time Table w.e.f. 07.09.2026. Lab faculty remain NULL until assigned by admin.'
  )
  on conflict (class_section_id, academic_session_id, version) do update
    set effective_from = '2026-09-07',
        default_room = 'CR 304',
        is_official = true,
        is_active = true
  returning id into v_tt_id;

  -- Idempotency: Only populate official v1 activities if empty for this timetable version
  -- so running seed.sql again never duplicates rows or wipes admin edits!
  if not exists (select 1 from public.timetable_activities where timetable_id = v_tt_id) then
    insert into public.timetable_activities (
      timetable_id, day_of_week, period_start, period_end, start_time, end_time,
      activity_type, activity_name, subject_id, subject_code, faculty_id,
      subgroup_id, subgroup_code, classroom, continuous_group_key, is_continuous,
      duration_minutes, attendance_enabled, observation_interval_minutes, expected_observations, notes
    )
    values
      -- =====================================================================
      -- MONDAY (day_of_week = 1)
      -- 11:00–12:40 continuous 100-min lab: B1=DSA LAB (CS 303), B2=EC Shannon Block (CS 304)
      -- Note: faculty_id is strictly NULL for labs until assigned by admin!
      -- =====================================================================
      (v_tt_id, 1, 1, 2, '11:00:00', '12:40:00', 'lab', 'DSA LAB', v_sub_cs303, 'CS 303', null,
       v_b1_id, 'B1', 'CR 304', 'MON_1100_1240_LAB', true, 100, true, 5, 20, 'Continuous 100-min lab for Subgroup B1'),
      (v_tt_id, 1, 1, 2, '11:00:00', '12:40:00', 'lab', 'EC Shannon Block', v_sub_cs304, 'CS 304', null,
       v_b2_id, 'B2', 'CR 304', 'MON_1100_1240_LAB', true, 100, true, 5, 20, 'Continuous 100-min lab for Subgroup B2'),
      (v_tt_id, 1, 3, 3, '12:40:00', '13:30:00', 'lecture', 'MATHS', v_sub_cs302, 'CS 302', v_fac_tomar,
       null, null, 'NRB 108', null, false, 50, true, 5, 10, 'Room override from official timetable: NRB 108'),
      (v_tt_id, 1, 4, 4, '13:30:00', '14:20:00', 'lecture', 'DS', v_sub_cs303, 'CS 303', v_fac_rishi,
       null, null, 'NRB 108', null, false, 50, true, 5, 10, 'Room override from official timetable: NRB 108'),
      (v_tt_id, 1, 0, 0, '14:20:00', '14:50:00', 'lunch', 'LUNCH BREAK', null, null, null,
       null, null, null, null, false, 30, false, 5, 0, 'No attendance during lunch'),
      (v_tt_id, 1, 5, 5, '14:50:00', '15:40:00', 'lecture', 'DCS', v_sub_cs304, 'CS 304', v_fac_sapna,
       null, null, 'CR 304', null, false, 50, true, 5, 10, null),
      (v_tt_id, 1, 6, 6, '15:40:00', '16:30:00', 'lecture', 'EEES', v_sub_es301, 'ES 301', v_fac_prabha,
       null, null, 'CR 304', null, false, 50, true, 5, 10, null),
      (v_tt_id, 1, 7, 7, '16:30:00', '17:20:00', 'lecture', 'OOPM', v_sub_cs305, 'CS 305', v_fac_priusha,
       null, null, 'CR 304', null, false, 50, true, 5, 10, null),

      -- =====================================================================
      -- TUESDAY (day_of_week = 2)
      -- 14:50–16:30 continuous 100-min lab: B1=EC Shannon Block (CS 304), B2=Network Lab (CS 305)
      -- =====================================================================
      (v_tt_id, 2, 1, 1, '11:00:00', '11:50:00', 'lecture', 'EEES', v_sub_es301, 'ES 301', v_fac_prabha,
       null, null, 'CR 304', null, false, 50, true, 5, 10, null),
      (v_tt_id, 2, 2, 2, '11:50:00', '12:40:00', 'lecture', 'MATHS', v_sub_cs302, 'CS 302', v_fac_tomar,
       null, null, 'CR 304', null, false, 50, true, 5, 10, null),
      (v_tt_id, 2, 3, 3, '12:40:00', '13:30:00', 'lecture', 'DS', v_sub_cs303, 'CS 303', v_fac_rishi,
       null, null, 'CR 304', null, false, 50, true, 5, 10, null),
      (v_tt_id, 2, 4, 4, '13:30:00', '14:20:00', 'lecture', 'DCS', v_sub_cs304, 'CS 304', v_fac_sapna,
       null, null, 'CR 304', null, false, 50, true, 5, 10, null),
      (v_tt_id, 2, 0, 0, '14:20:00', '14:50:00', 'lunch', 'LUNCH BREAK', null, null, null,
       null, null, null, null, false, 30, false, 5, 0, 'No attendance during lunch'),
      (v_tt_id, 2, 5, 6, '14:50:00', '16:30:00', 'lab', 'EC Shannon Block', v_sub_cs304, 'CS 304', null,
       v_b1_id, 'B1', 'CR 304', 'TUE_1450_1630_LAB', true, 100, true, 5, 20, 'Continuous 100-min lab for Subgroup B1'),
      (v_tt_id, 2, 5, 6, '14:50:00', '16:30:00', 'lab', 'Network Lab', v_sub_cs305, 'CS 305', null,
       v_b2_id, 'B2', 'CR 304', 'TUE_1450_1630_LAB', true, 100, true, 5, 20, 'Continuous 100-min lab for Subgroup B2'),
      (v_tt_id, 2, 7, 7, '16:30:00', '17:20:00', 'lecture', 'OOPM', v_sub_cs305, 'CS 305', v_fac_priusha,
       null, null, 'CR 304', null, false, 50, true, 5, 10, null),

      -- =====================================================================
      -- WEDNESDAY (day_of_week = 3)
      -- 15:40–17:20 continuous 100-min lab: B1=Python Lab (CS 306), B2=DSA LAB (CS 303)
      -- =====================================================================
      (v_tt_id, 3, 1, 1, '11:00:00', '11:50:00', 'lecture', 'MATHS', v_sub_cs302, 'CS 302', v_fac_tomar,
       null, null, 'CR 304', null, false, 50, true, 5, 10, null),
      (v_tt_id, 3, 2, 2, '11:50:00', '12:40:00', 'lecture', 'OOPM', v_sub_cs305, 'CS 305', v_fac_priusha,
       null, null, 'CR 304', null, false, 50, true, 5, 10, null),
      (v_tt_id, 3, 3, 3, '12:40:00', '13:30:00', 'lecture', 'DS', v_sub_cs303, 'CS 303', v_fac_rishi,
       null, null, 'CR 304', null, false, 50, true, 5, 10, null),
      (v_tt_id, 3, 4, 4, '13:30:00', '14:20:00', 'lecture', 'DCS', v_sub_cs304, 'CS 304', v_fac_sapna,
       null, null, 'CR 304', null, false, 50, true, 5, 10, null),
      (v_tt_id, 3, 0, 0, '14:20:00', '14:50:00', 'lunch', 'LUNCH BREAK', null, null, null,
       null, null, null, null, false, 30, false, 5, 0, 'No attendance during lunch'),
      (v_tt_id, 3, 5, 5, '14:50:00', '15:40:00', 'lecture', 'EEES', v_sub_es301, 'ES 301', v_fac_prabha,
       null, null, 'CR 304', null, false, 50, true, 5, 10, null),
      (v_tt_id, 3, 6, 7, '15:40:00', '17:20:00', 'lab', 'Python Lab', v_sub_cs306, 'CS 306', null,
       v_b1_id, 'B1', 'CR 304', 'WED_1540_1720_LAB', true, 100, true, 5, 20, 'Continuous 100-min lab for Subgroup B1'),
      (v_tt_id, 3, 6, 7, '15:40:00', '17:20:00', 'lab', 'DSA LAB', v_sub_cs303, 'CS 303', null,
       v_b2_id, 'B2', 'CR 304', 'WED_1540_1720_LAB', true, 100, true, 5, 20, 'Continuous 100-min lab for Subgroup B2'),

      -- =====================================================================
      -- THURSDAY (day_of_week = 4)
      -- P1–P4 explicit room override: NRB 106
      -- 14:50–16:30 continuous 100-min lab: B1=Network Lab (CS 305), B2=Python Lab (CS 306)
      -- =====================================================================
      (v_tt_id, 4, 1, 1, '11:00:00', '11:50:00', 'lecture', 'DCS', v_sub_cs304, 'CS 304', v_fac_sapna,
       null, null, 'NRB 106', null, false, 50, true, 5, 10, 'Room override from official timetable: NRB 106'),
      (v_tt_id, 4, 2, 2, '11:50:00', '12:40:00', 'lecture', 'DS', v_sub_cs303, 'CS 303', v_fac_rishi,
       null, null, 'NRB 106', null, false, 50, true, 5, 10, 'Room override from official timetable: NRB 106'),
      (v_tt_id, 4, 3, 3, '12:40:00', '13:30:00', 'lecture', 'MATHS', v_sub_cs302, 'CS 302', v_fac_tomar,
       null, null, 'NRB 106', null, false, 50, true, 5, 10, 'Room override from official timetable: NRB 106'),
      (v_tt_id, 4, 4, 4, '13:30:00', '14:20:00', 'lecture', 'EEES', v_sub_es301, 'ES 301', v_fac_prabha,
       null, null, 'NRB 106', null, false, 50, true, 5, 10, 'Room override from official timetable: NRB 106'),
      (v_tt_id, 4, 0, 0, '14:20:00', '14:50:00', 'lunch', 'LUNCH BREAK', null, null, null,
       null, null, null, null, false, 30, false, 5, 0, 'No attendance during lunch'),
      (v_tt_id, 4, 5, 6, '14:50:00', '16:30:00', 'lab', 'Network Lab', v_sub_cs305, 'CS 305', null,
       v_b1_id, 'B1', 'CR 304', 'THU_1450_1630_LAB', true, 100, true, 5, 20, 'Continuous 100-min lab for Subgroup B1'),
      (v_tt_id, 4, 5, 6, '14:50:00', '16:30:00', 'lab', 'Python Lab', v_sub_cs306, 'CS 306', null,
       v_b2_id, 'B2', 'CR 304', 'THU_1450_1630_LAB', true, 100, true, 5, 20, 'Continuous 100-min lab for Subgroup B2'),
      (v_tt_id, 4, 7, 7, '16:30:00', '17:20:00', 'lecture', 'OOPM', v_sub_cs305, 'CS 305', v_fac_priusha,
       null, null, 'CR 304', null, false, 50, true, 5, 10, null),

      -- =====================================================================
      -- FRIDAY (day_of_week = 5)
      -- 15:40–17:20 continuous 100-min PBL: Ms. Smriti Bhadoriya
      -- =====================================================================
      (v_tt_id, 5, 1, 1, '11:00:00', '11:50:00', 'lecture', 'OOPM', v_sub_cs305, 'CS 305', v_fac_priusha,
       null, null, 'CR 304', null, false, 50, true, 5, 10, null),
      (v_tt_id, 5, 2, 2, '11:50:00', '12:40:00', 'lecture', 'DCS', v_sub_cs304, 'CS 304', v_fac_sapna,
       null, null, 'CR 304', null, false, 50, true, 5, 10, null),
      (v_tt_id, 5, 3, 3, '12:40:00', '13:30:00', 'lecture', 'DS', v_sub_cs303, 'CS 303', v_fac_rishi,
       null, null, 'CR 304', null, false, 50, true, 5, 10, null),
      (v_tt_id, 5, 4, 4, '13:30:00', '14:20:00', 'lecture', 'MATHS', v_sub_cs302, 'CS 302', v_fac_tomar,
       null, null, 'CR 304', null, false, 50, true, 5, 10, null),
      (v_tt_id, 5, 0, 0, '14:20:00', '14:50:00', 'lunch', 'LUNCH BREAK', null, null, null,
       null, null, null, null, false, 30, false, 5, 0, 'No attendance during lunch'),
      (v_tt_id, 5, 5, 5, '14:50:00', '15:40:00', 'lecture', 'EEES', v_sub_es301, 'ES 301', v_fac_prabha,
       null, null, 'CR 304', null, false, 50, true, 5, 10, null),
      (v_tt_id, 5, 6, 7, '15:40:00', '17:20:00', 'pbl', 'PBL', v_sub_pbl, 'PBL', v_fac_smriti,
       null, null, 'CR 304', 'FRI_1540_1720_PBL', true, 100, true, 5, 20, 'Continuous 100-min Project-Based Learning session'),

      -- =====================================================================
      -- SATURDAY (day_of_week = 6): NIWD – No Instructional Working Day
      -- =====================================================================
      (v_tt_id, 6, 0, 0, '00:00:00', '23:59:59', 'niwd', 'NIWD – No Instructional Working Day', null, null, null,
       null, null, null, null, false, 1439, false, 5, 0, 'No classes, no attendance, no automation on Saturday');

    insert into public.timetable_import_logs (timetable_id, format, filename, rows_processed, rows_created, status, summary)
    values (
      v_tt_id,
      'seed',
      'official_itm_gwalior_batch_d_2026.sql',
      40,
      40,
      'applied',
      jsonb_build_object('source', 'Official ITM Gwalior Batch D Timetable w.e.f. 07.09.2026')
    );
  end if;

  -- 8b. Default Attendance Settings for Batch D
  insert into public.attendance_settings (
    class_section_id, lecture_duration_minutes, lab_duration_minutes,
    observation_interval_minutes, lecture_expected_observations, lab_expected_observations,
    attendance_threshold_percent, continuous_lab_policy, auto_create_sessions,
    allow_manual_corrections, timezone
  )
  values (
    v_section_id, 50, 100, 5, 10, 20, 75.00, 'single_session', true, true, 'Asia/Kolkata'
  )
  on conflict (class_section_id) do nothing;

  -- 8c. Official Timetable Version Snapshot
  insert into public.timetable_versions (
    timetable_id, version_number, effective_from, change_summary, snapshot, is_current
  )
  values (
    v_tt_id, 1, '2026-09-07',
    'Official ITM Gwalior Batch D timetable seeded (w.e.f. 07.09.2026)',
    jsonb_build_object('room', 'CR 304', 'session', 'July–December 2026', 'batch', 'D', 'semester', 3),
    true
  )
  on conflict (timetable_id, version_number) do nothing;

  -- 9. Default Application Settings
  insert into public.application_settings (key, value, category, description, is_public)
  values
    ('institute_info', jsonb_build_object(
      'name', 'Institute of Technology & Management, Gwalior',
      'short_name', 'ITM Gwalior',
      'website', 'https://www.itmgoi.in',
      'department', 'CSE',
      'branch', 'CS',
      'semester', 3,
      'batch', 'D',
      'academic_session', 'July–December 2026',
      'default_classroom', 'CR 304',
      'timetable_effective_date', '2026-09-07',
      'timezone', 'Asia/Kolkata'
    ), 'academic', 'Official institute and default section configuration', true),
    ('attendance_policy', jsonb_build_object(
      'default_threshold_percent', 75,
      'observation_interval_minutes', 5,
      'continuous_lab_split_policy', 'single_session',
      'auto_start_sessions', true,
      'low_attendance_alert_percent', 75
    ), 'attendance', 'Automated attendance scheduling and calculation rules', true),
    ('ai_recognition', jsonb_build_object(
      'similarity_threshold', 0.45,
      'detection_min_confidence', 0.60,
      'min_face_size_px', 48,
      'min_blur_variance', 60.0,
      'backend', 'auto'
    ), 'ai', 'Face detection and recognition thresholds', false),
    ('examination_monitoring', jsonb_build_object(
      'yaw_threshold', 28.0,
      'pitch_up_threshold', 22.0,
      'pitch_down_threshold', 22.0,
      'sustained_seconds', 4.0,
      'alert_cooldown_seconds', 30.0,
      'video_recording_enabled', false
    ), 'examination', 'Head-pose monitoring thresholds (indicators for faculty review only)', false)
  on conflict (key) do nothing;
end $$;
