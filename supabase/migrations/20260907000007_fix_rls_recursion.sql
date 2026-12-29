-- =============================================================================
-- PRESENTX - FIX RLS INFINITE RECURSION (attendance_sessions <-> attendance_records)
-- Migration: 20260907000007_fix_rls_recursion.sql
-- Breaks mutual RLS dependency via scoped SECURITY DEFINER helper functions.
-- =============================================================================

create or replace function public.student_has_attendance_record(p_session_id uuid)
returns boolean
language sql
stable
security definer
set search_path = public
as $$
  select exists (
    select 1
    from public.attendance_records ar
    where ar.session_id = p_session_id
      and ar.student_id = public.current_student_id()
  );
$$;

create or replace function public.faculty_can_view_attendance_session(p_session_id uuid)
returns boolean
language sql
stable
security definer
set search_path = public
as $$
  select exists (
    select 1
    from public.attendance_sessions s
    where s.id = p_session_id
      and (
        s.faculty_id = public.current_faculty_id()
        or exists (
          select 1
          from public.subject_faculty sf
          where sf.faculty_id = public.current_faculty_id()
            and sf.subject_id = s.subject_id
        )
      )
  );
$$;

create or replace function public.faculty_owns_attendance_session(p_session_id uuid)
returns boolean
language sql
stable
security definer
set search_path = public
as $$
  select exists (
    select 1
    from public.attendance_sessions s
    where s.id = p_session_id
      and s.faculty_id = public.current_faculty_id()
  );
$$;

revoke execute on function public.student_has_attendance_record(uuid) from public, anon;
revoke execute on function public.faculty_can_view_attendance_session(uuid) from public, anon;
revoke execute on function public.faculty_owns_attendance_session(uuid) from public, anon;
grant execute on function public.student_has_attendance_record(uuid) to authenticated;
grant execute on function public.faculty_can_view_attendance_session(uuid) to authenticated;
grant execute on function public.faculty_owns_attendance_session(uuid) to authenticated;

drop policy if exists "att_sessions_student_select" on public.attendance_sessions;
create policy "att_sessions_student_select" on public.attendance_sessions
  for select to authenticated
  using (public.is_student() and public.student_has_attendance_record(id));

drop policy if exists "att_obs_faculty_select" on public.attendance_observations;
create policy "att_obs_faculty_select" on public.attendance_observations
  for select to authenticated
  using (public.is_faculty() and public.faculty_can_view_attendance_session(session_id));

drop policy if exists "att_records_faculty_select" on public.attendance_records;
create policy "att_records_faculty_select" on public.attendance_records
  for select to authenticated
  using (public.is_faculty() and public.faculty_can_view_attendance_session(session_id));

drop policy if exists "att_records_faculty_update" on public.attendance_records;
create policy "att_records_faculty_update" on public.attendance_records
  for update to authenticated
  using (public.is_faculty() and public.faculty_owns_attendance_session(session_id))
  with check (public.is_faculty() and public.faculty_owns_attendance_session(session_id));

drop policy if exists "att_obs_matches_faculty_select" on public.attendance_observation_matches;
create policy "att_obs_matches_faculty_select" on public.attendance_observation_matches
  for select to authenticated
  using (public.is_faculty() and public.faculty_owns_attendance_session(session_id));
