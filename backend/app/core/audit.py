"""Audit logging helper for security-sensitive actions."""

from __future__ import annotations

import logging
from typing import Any

from app.core.auth import AuthenticatedUser
from app.supabase.client import supabase_client

logger = logging.getLogger(__name__)


async def write_audit_log(
    actor: AuthenticatedUser | None,
    action: str,
    resource_type: str,
    resource_id: str | None = None,
    details: dict[str, Any] | None = None,
) -> None:
    if not supabase_client.has_service_role:
        return
    try:
        await supabase_client.insert(
            "audit_logs",
            {
                "actor_profile_id": actor.id if actor else None,
                "actor_email": actor.email if actor else "system",
                "actor_role": actor.role if actor else "system",
                "action": action,
                "resource_type": resource_type,
                "resource_id": resource_id,
                "details": details or {},
            },
            use_service_role=True,
        )
    except Exception as exc:
        logger.warning("Failed to write audit log (%s): %s", action, exc)
