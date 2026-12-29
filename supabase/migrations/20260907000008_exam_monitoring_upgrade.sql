-- =============================================================================
-- PRESENTX - EXAMINATION MONITORING UPGRADE
-- Migration: 20260907000008_exam_monitoring_upgrade.sql
-- Adds severity levels (low | medium | high), object_label, bbox, and expanded
-- alert categories (mobile_phone_detected, frequent_head_movement, looking_away,
-- camera_interrupted).
-- =============================================================================

alter table public.examination_alerts
  add column if not exists severity text not null default 'low'
  check (severity in ('low', 'medium', 'high'));

alter table public.examination_alerts
  add column if not exists object_label text;

alter table public.examination_alerts
  add column if not exists bbox jsonb;

alter table public.examination_alerts
  drop constraint if exists examination_alerts_alert_category_check;

alter table public.examination_alerts
  add constraint examination_alerts_alert_category_check
  check (alert_category in (
    'sustained_left_orientation',
    'sustained_right_orientation',
    'sustained_upward_orientation',
    'sustained_downward_orientation',
    'looking_away',
    'frequent_head_movement',
    'mobile_phone_detected',
    'face_not_visible',
    'multiple_faces_detected',
    'camera_interrupted',
    'low_camera_quality'
  ));

create index if not exists idx_exam_alerts_severity on public.examination_alerts(severity);
