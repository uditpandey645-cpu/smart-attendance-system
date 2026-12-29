"""Supabase HTTP/REST/Auth/Storage client wrapper.

Uses httpx directly against Supabase PostgREST, Auth, and Storage APIs so it
stays lightweight and compatible across Python 3.10-3.14 without native SDK
breakages. All privileged calls stay strictly server-side.
"""

from __future__ import annotations

import contextvars
import logging
from typing import Any
from urllib.parse import quote

import httpx

from app.core.config import Settings, get_settings

logger = logging.getLogger(__name__)

# Holds the validated caller's Supabase access token for the current request so
# endpoints gracefully fall back to RLS-enforced user JWT when service_role is unset.
current_user_jwt: contextvars.ContextVar[str | None] = contextvars.ContextVar(
    "presentx_current_user_jwt", default=None
)


class SupabaseError(RuntimeError):
    """Raised when a Supabase request fails."""

    def __init__(self, message: str, status_code: int = 500, payload: Any = None) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.payload = payload


class SupabaseClient:
    """Thin async client for Supabase PostgREST, Auth, and private Storage."""

    def __init__(self, settings: Settings | None = None) -> None:
        self.settings = settings or get_settings()
        self.base_url = self.settings.supabase_url.rstrip("/")

    @property
    def is_configured(self) -> bool:
        return self.settings.supabase_configured

    @property
    def has_service_role(self) -> bool:
        return self.settings.supabase_admin_configured

    def _headers(
        self,
        *,
        use_service_role: bool = False,
        user_jwt: str | None = None,
        extra: dict[str, str] | None = None,
    ) -> dict[str, str]:
        fallback_jwt = user_jwt or current_user_jwt.get()
        if use_service_role and self.has_service_role:
            api_key = self.settings.supabase_service_role_key
            bearer = self.settings.supabase_service_role_key
        elif use_service_role and fallback_jwt and self.is_configured:
            # Least-privilege RLS mode: execute as the validated authenticated caller
            api_key = self.settings.effective_supabase_public_key
            bearer = fallback_jwt
        elif use_service_role:
            raise SupabaseError(
                "SUPABASE_SERVICE_ROLE_KEY is not configured in backend .env (and no authenticated user session is active)",
                status_code=503,
            )
        else:
            if not self.is_configured:
                raise SupabaseError(
                    "SUPABASE_URL and SUPABASE_PUBLISHABLE_KEY (or SUPABASE_ANON_KEY) are not configured in .env",
                    status_code=503,
                )
            api_key = self.settings.effective_supabase_public_key
            bearer = fallback_jwt if fallback_jwt else (api_key if api_key.startswith("eyJ") else None)

        headers = {
            "apikey": api_key,
            "Content-Type": "application/json",
        }
        if bearer:
            headers["Authorization"] = f"Bearer {bearer}"
        if extra:
            headers.update(extra)
        return headers

    async def health_check(self) -> dict[str, Any]:
        if not self.is_configured:
            return {
                "configured": False,
                "reachable": False,
                "service_role_configured": False,
                "message": "Set SUPABASE_URL and SUPABASE_PUBLISHABLE_KEY in .env",
            }
        try:
            async with httpx.AsyncClient(timeout=8.0) as client:
                auth_resp = await client.get(
                    f"{self.base_url}/auth/v1/health",
                    headers={"apikey": self.settings.effective_supabase_public_key},
                )
                rest_resp = await client.get(
                    f"{self.base_url}/rest/v1/departments",
                    params={"select": "id", "limit": "1"},
                    headers=self._headers(use_service_role=self.has_service_role),
                )
            auth_ok = auth_resp.status_code == 200
            # HTTP 200/206 = readable; HTTP 401/403 (code 42501) = table EXISTS and RLS blocks anon!
            schema_ok = rest_resp.status_code in (200, 206) or (
                rest_resp.status_code in (401, 403) and "42501" in rest_resp.text
            )
            mode = "service_role" if self.has_service_role else "rls_user_jwt"
            return {
                "configured": True,
                "reachable": auth_ok,
                "schema_ready": schema_ok,
                "service_role_configured": self.has_service_role,
                "auth_mode": mode,
                "auth_status_code": auth_resp.status_code,
                "rest_status_code": rest_resp.status_code,
                "message": (
                    f"Connected to Supabase (schema ready, RLS active, mode={mode})"
                    if schema_ok
                    else (
                        "Supabase project reachable; run migrations in supabase/migrations/ and supabase/seed.sql"
                        if auth_ok and rest_resp.status_code == 404
                        else rest_resp.text[:240]
                    )
                ),
            }
        except Exception as exc:
            return {
                "configured": True,
                "reachable": False,
                "schema_ready": False,
                "service_role_configured": self.has_service_role,
                "message": str(exc),
            }

    # -------------------------------------------------------------------------
    # AUTH
    # -------------------------------------------------------------------------
    async def get_auth_user(self, access_token: str) -> dict[str, Any]:
        if not self.is_configured:
            raise SupabaseError("Supabase is not configured", status_code=503)
        async with httpx.AsyncClient(timeout=10.0) as client:
            resp = await client.get(
                f"{self.base_url}/auth/v1/user",
                headers={
                    "apikey": self.settings.effective_supabase_public_key,
                    "Authorization": f"Bearer {access_token}",
                },
            )
        if resp.status_code != 200:
            raise SupabaseError("Invalid or expired authentication token", status_code=401)
        return resp.json()

    async def admin_create_user(
        self,
        email: str,
        password: str,
        full_name: str,
        role: str,
        email_confirm: bool = True,
    ) -> dict[str, Any]:
        async with httpx.AsyncClient(timeout=15.0) as client:
            resp = await client.post(
                f"{self.base_url}/auth/v1/admin/users",
                headers=self._headers(use_service_role=True),
                json={
                    "email": email,
                    "password": password,
                    "email_confirm": email_confirm,
                    "user_metadata": {"full_name": full_name},
                    "app_metadata": {"role": role},
                },
            )
        if resp.status_code not in (200, 201):
            raise SupabaseError(f"Failed to create auth user: {resp.text}", status_code=resp.status_code)
        return resp.json()

    # -------------------------------------------------------------------------
    # POSTGREST CRUD
    # -------------------------------------------------------------------------
    async def select(
        self,
        table: str,
        *,
        select: str = "*",
        filters: dict[str, Any] | None = None,
        order: str | None = None,
        limit: int | None = None,
        offset: int | None = None,
        use_service_role: bool = True,
        user_jwt: str | None = None,
    ) -> list[dict[str, Any]]:
        params: dict[str, str] = {"select": select}
        if filters:
            for k, v in filters.items():
                params[k] = str(v)
        if order:
            params["order"] = order
        if limit is not None:
            params["limit"] = str(limit)
        if offset is not None:
            params["offset"] = str(offset)

        async with httpx.AsyncClient(timeout=15.0) as client:
            resp = await client.get(
                f"{self.base_url}/rest/v1/{table}",
                params=params,
                headers=self._headers(use_service_role=use_service_role, user_jwt=user_jwt),
            )
        if resp.status_code not in (200, 206):
            raise SupabaseError(f"SELECT {table} failed: {resp.text}", status_code=resp.status_code)
        data = resp.json()
        return data if isinstance(data, list) else []

    async def insert(
        self,
        table: str,
        payload: dict[str, Any] | list[dict[str, Any]],
        *,
        on_conflict: str | None = None,
        upsert: bool = False,
        use_service_role: bool = True,
        user_jwt: str | None = None,
    ) -> list[dict[str, Any]]:
        params: dict[str, str] = {}
        prefer_parts = ["return=representation"]
        if upsert:
            prefer_parts.append("resolution=merge-duplicates")
        if on_conflict:
            params["on_conflict"] = on_conflict

        async with httpx.AsyncClient(timeout=15.0) as client:
            resp = await client.post(
                f"{self.base_url}/rest/v1/{table}",
                params=params,
                headers=self._headers(
                    use_service_role=use_service_role,
                    user_jwt=user_jwt,
                    extra={"Prefer": ",".join(prefer_parts)},
                ),
                json=payload,
            )
        if resp.status_code not in (200, 201):
            raise SupabaseError(f"INSERT {table} failed: {resp.text}", status_code=resp.status_code)
        data = resp.json()
        return data if isinstance(data, list) else ([data] if data else [])

    async def update(
        self,
        table: str,
        filters: dict[str, Any],
        payload: dict[str, Any],
        *,
        use_service_role: bool = True,
        user_jwt: str | None = None,
    ) -> list[dict[str, Any]]:
        params = {k: str(v) for k, v in filters.items()}
        async with httpx.AsyncClient(timeout=15.0) as client:
            resp = await client.patch(
                f"{self.base_url}/rest/v1/{table}",
                params=params,
                headers=self._headers(
                    use_service_role=use_service_role,
                    user_jwt=user_jwt,
                    extra={"Prefer": "return=representation"},
                ),
                json=payload,
            )
        if resp.status_code not in (200, 204):
            raise SupabaseError(f"UPDATE {table} failed: {resp.text}", status_code=resp.status_code)
        if not resp.text:
            return []
        data = resp.json()
        return data if isinstance(data, list) else [data]

    async def delete(
        self,
        table: str,
        filters: dict[str, Any],
        *,
        use_service_role: bool = True,
        user_jwt: str | None = None,
    ) -> list[dict[str, Any]]:
        params = {k: str(v) for k, v in filters.items()}
        async with httpx.AsyncClient(timeout=15.0) as client:
            resp = await client.delete(
                f"{self.base_url}/rest/v1/{table}",
                params=params,
                headers=self._headers(
                    use_service_role=use_service_role,
                    user_jwt=user_jwt,
                    extra={"Prefer": "return=representation"},
                ),
            )
        if resp.status_code not in (200, 204):
            raise SupabaseError(f"DELETE {table} failed: {resp.text}", status_code=resp.status_code)
        if not resp.text:
            return []
        data = resp.json()
        return data if isinstance(data, list) else [data]

    # -------------------------------------------------------------------------
    # PRIVATE STORAGE
    # -------------------------------------------------------------------------
    async def upload_bytes(
        self,
        bucket: str,
        path: str,
        data: bytes,
        content_type: str = "application/octet-stream",
        upsert: bool = True,
    ) -> str:
        encoded = quote(path, safe="/")
        headers = self._headers(use_service_role=True)
        headers["Content-Type"] = content_type
        headers["x-upsert"] = "true" if upsert else "false"
        async with httpx.AsyncClient(timeout=30.0) as client:
            resp = await client.post(
                f"{self.base_url}/storage/v1/object/{bucket}/{encoded}",
                headers=headers,
                content=data,
            )
        if resp.status_code not in (200, 201):
            raise SupabaseError(f"Storage upload failed ({bucket}/{path}): {resp.text}", status_code=resp.status_code)
        return path

    async def download_bytes(self, bucket: str, path: str) -> bytes:
        encoded = quote(path, safe="/")
        headers = self._headers(use_service_role=True)
        headers.pop("Content-Type", None)
        async with httpx.AsyncClient(timeout=30.0) as client:
            resp = await client.get(
                f"{self.base_url}/storage/v1/object/authenticated/{bucket}/{encoded}",
                headers=headers,
            )
        if resp.status_code != 200:
            raise SupabaseError(f"Storage download failed ({bucket}/{path}): {resp.text}", status_code=resp.status_code)
        return resp.content

    async def create_signed_url(self, bucket: str, path: str, expires_in: int = 300) -> str:
        encoded = quote(path, safe="/")
        async with httpx.AsyncClient(timeout=10.0) as client:
            resp = await client.post(
                f"{self.base_url}/storage/v1/object/sign/{bucket}/{encoded}",
                headers=self._headers(use_service_role=True),
                json={"expiresIn": expires_in},
            )
        if resp.status_code != 200:
            raise SupabaseError(f"Signed URL failed ({bucket}/{path}): {resp.text}", status_code=resp.status_code)
        signed_path = resp.json().get("signedURL", "")
        if signed_path.startswith("http"):
            return signed_path
        return f"{self.base_url}/storage/v1{signed_path}"


supabase_client = SupabaseClient()
