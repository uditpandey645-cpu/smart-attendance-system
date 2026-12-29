"""Secure CLI script to provision the initial PresentX Administrator account.

Usage (PowerShell):
  cd backend
  python scripts/provision_admin.py --email uditpandey645@gmail.com --name "PresentX Admin"
"""

from __future__ import annotations

import argparse
import asyncio
import getpass
import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.supabase.client import supabase_client


async def run(email: str, full_name: str, password: str) -> None:
    if not supabase_client.has_service_role:
        print("ERROR: Set SUPABASE_URL, SUPABASE_ANON_KEY, and SUPABASE_SERVICE_ROLE_KEY in .env first.")
        sys.exit(1)

    admins = await supabase_client.select("profiles", select="id,email", filters={"role": "eq.admin"}, limit=1, use_service_role=True)
    if admins:
        print(f"An administrator already exists ({admins[0]['email']}). Aborting.")
        sys.exit(1)

    auth_user = await supabase_client.admin_create_user(email=email, password=password, full_name=full_name, role="admin")
    uid = auth_user["id"]
    await supabase_client.insert(
        "profiles",
        {"id": uid, "email": email, "full_name": full_name, "role": "admin", "is_active": True},
        on_conflict="id",
        upsert=True,
        use_service_role=True,
    )
    print(f"SUCCESS: Created initial administrator {email} (UUID: {uid})")


def main() -> None:
    parser = argparse.ArgumentParser(description="Provision initial PresentX administrator")
    parser.add_argument("--email", required=True)
    parser.add_argument("--name", required=True)
    args = parser.parse_args()
    password = getpass.getpass("Enter strong administrator password (min 10 chars): ")
    if len(password) < 10:
        print("ERROR: Password must be at least 10 characters.")
        sys.exit(1)
    asyncio.run(run(args.email, args.name, password))


if __name__ == "__main__":
    main()
