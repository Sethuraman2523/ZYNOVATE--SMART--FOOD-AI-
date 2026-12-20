"""Seed standard RBAC roles and an optional bootstrap admin account from environment."""

import argparse
import getpass
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from dotenv import load_dotenv
from sqlalchemy import select

load_dotenv()

from app.core.security import hash_password
from app.database.connection import SessionLocal
from app.models.user import Role, RoleName, User

ROLE_DESCRIPTIONS = {
    RoleName.ADMIN.value: "Full administrative access across the platform.",
    RoleName.STORE_MANAGER.value: "Manage products, pricing approvals, inventory, and surplus.",
    RoleName.STAFF.value: "Record sales, update stock, verify batches, and handle handovers.",
    RoleName.DONATION_PARTNER.value: "View eligible donations and manage acceptance/pickups.",
}


def main() -> None:
    parser = argparse.ArgumentParser(description="Seed RBAC roles and optionally create initial admin.")
    parser.add_argument(
        "--create-admin",
        action="store_true",
        help="Interactively prompt for initial admin email and password (never echoed).",
    )
    args = parser.parse_args()

    db = SessionLocal()
    try:
        for role_name, description in ROLE_DESCRIPTIONS.items():
            existing = db.scalar(select(Role).where(Role.name == role_name))
            if existing is None:
                db.add(Role(name=role_name, description=description))
        db.commit()

        admin_email = os.getenv("BOOTSTRAP_ADMIN_EMAIL", "").strip().lower()
        admin_password = os.getenv("BOOTSTRAP_ADMIN_PASSWORD", "")
        admin_name = os.getenv("BOOTSTRAP_ADMIN_FULL_NAME", "System Administrator")

        if args.create_admin and not (admin_email and admin_password):
            admin_email = input("Admin email: ").strip().lower()
            admin_name = input("Admin full name [System Administrator]: ").strip() or "System Administrator"
            admin_password = getpass.getpass("Admin password (min 12 chars): ")
            confirm = getpass.getpass("Confirm admin password: ")
            if admin_password != confirm:
                raise SystemExit("Passwords do not match. Aborting admin creation.")

        if admin_email and admin_password:
            if len(admin_password) < 12:
                raise SystemExit("Bootstrap admin password must be at least 12 characters.")
            existing_admin = db.scalar(select(User).where(User.email == admin_email))
            if existing_admin is None:
                admin_role = db.scalar(select(Role).where(Role.name == RoleName.ADMIN.value))
                db.add(
                    User(
                        email=admin_email,
                        full_name=admin_name,
                        hashed_password=hash_password(admin_password),
                        role_id=admin_role.id,
                        is_active=True,
                    )
                )
                db.commit()
                print(f"Created bootstrap admin: {admin_email}")
            else:
                print(f"Bootstrap admin already exists: {admin_email}")
        print("Roles seeded successfully.")
    finally:
        db.close()


if __name__ == "__main__":
    main()
