-- =============================================================================
-- PRESENTX - EXPLICIT DATA API GRANTS FOR AUTHENTICATED ROLE
-- Migration: 20260907000006_grant_authenticated_data_api.sql
-- Required on newer Supabase projects where public tables are not auto-granted.
-- Row-Level Security (RLS) still strictly enforces per-role/per-user row access.
-- `anon` retains zero access to protected tables.
-- =============================================================================

grant usage on schema public to authenticated;
grant select, insert, update, delete on all tables in schema public to authenticated;
grant usage, select on all sequences in schema public to authenticated;

alter default privileges in schema public grant select, insert, update, delete on tables to authenticated;
alter default privileges in schema public grant usage, select on sequences to authenticated;

revoke all on all tables in schema public from anon;
