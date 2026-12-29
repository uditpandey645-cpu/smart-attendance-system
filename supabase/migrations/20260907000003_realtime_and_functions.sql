-- =============================================================================
-- PRESENTX - SUPABASE REALTIME PUBLICATION & AUTH PROFILE TRIGGER
-- Migration: 20260907000003_realtime_and_functions.sql
-- =============================================================================

-- Automatically create a non-privileged 'student' profile on self-signup.
-- Admin and faculty accounts must be provisioned by an administrator via
-- backend service role / CLI. NEVER trust role from user_metadata for admin!
create or replace function public.handle_new_auth_user()
returns trigger
language plpgsql
security definer
set search_path = public
as $$
begin
  insert into public.profiles (id, email, full_name, role, is_active)
  values (
    new.id,
    new.email,
    coalesce(nullif(trim(new.raw_user_meta_data ->> 'full_name'), ''), split_part(new.email, '@', 1)),
    'student',
    true
  )
  on conflict (id) do nothing;
  return new;
end;
$$;

drop trigger if exists on_auth_user_created on auth.users;
create trigger on_auth_user_created
  after insert on auth.users
  for each row execute function public.handle_new_auth_user();

-- Enable Supabase Realtime on live dashboard tables
do $$
begin
  if exists (select 1 from pg_publication where pubname = 'supabase_realtime') then
    alter publication supabase_realtime add table public.attendance_sessions;
    alter publication supabase_realtime add table public.attendance_observations;
    alter publication supabase_realtime add table public.attendance_records;
    alter publication supabase_realtime add table public.examination_sessions;
    alter publication supabase_realtime add table public.examination_alerts;
    alter publication supabase_realtime add table public.cameras;
    alter publication supabase_realtime add table public.notifications;
    alter publication supabase_realtime add table public.timetable_activities;
  end if;
exception
  when duplicate_object then null;
end;
$$;
