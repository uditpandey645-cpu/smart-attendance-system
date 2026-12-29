-- =============================================================================
-- PRESENTX - HARDEN SECURITY DEFINER FUNCTION EXECUTE GRANTS
-- Migration: 20260907000005_harden_security_definer.sql
-- Prevents anonymous/public RPC calls to internal trigger & RLS helper functions.
-- =============================================================================

revoke execute on function public.handle_new_auth_user() from public, anon, authenticated;
revoke execute on function public.prevent_role_escalation() from public, anon, authenticated;

revoke execute on function public.current_user_role() from public, anon;
revoke execute on function public.is_admin() from public, anon;
revoke execute on function public.is_faculty() from public, anon;
revoke execute on function public.is_student() from public, anon;
revoke execute on function public.current_faculty_id() from public, anon;
revoke execute on function public.current_student_id() from public, anon;
revoke execute on function public.current_student_section_id() from public, anon;

grant execute on function public.current_user_role() to authenticated;
grant execute on function public.is_admin() to authenticated;
grant execute on function public.is_faculty() to authenticated;
grant execute on function public.is_student() to authenticated;
grant execute on function public.current_faculty_id() to authenticated;
grant execute on function public.current_student_id() to authenticated;
grant execute on function public.current_student_section_id() to authenticated;
