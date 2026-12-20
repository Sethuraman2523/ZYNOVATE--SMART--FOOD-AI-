"""Explicit SQLite local demonstration launcher for Zynovate FreshPulse AI Backend.

Used ONLY when PostgreSQL is not installed or unavailable on the local machine.
Production deployments MUST use PostgreSQL with Alembic migrations (`alembic upgrade head`).
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent
REPO_ROOT = BACKEND_DIR.parent

# Ensure backend/ is first on sys.path (so `app` resolves to backend/app, not root app.py)
if str(REPO_ROOT) not in sys.path:
    sys.path.append(str(REPO_ROOT))
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))
os.chdir(BACKEND_DIR)

# Configure explicit SQLite local demonstration environment before importing app.*
DEMO_DB_PATH = BACKEND_DIR / "zynovate_demo.db"
os.environ.setdefault("DATABASE_URL", f"sqlite:///{DEMO_DB_PATH.as_posix()}")
os.environ.setdefault("ENVIRONMENT", "development")
os.environ.setdefault("ML_SERVICE_ENABLED", "true")
os.environ.setdefault("ML_SERVICE_BASE_URL", "http://127.0.0.1:8001")
os.environ.setdefault("ML_SERVICE_PREDICT_PATH", "/predict")
os.environ.setdefault("PRICING_SERVICE_ENABLED", "true")
os.environ.setdefault("PRICING_SERVICE_BASE_URL", "http://127.0.0.1:8001")
os.environ.setdefault("PRICING_SERVICE_OPTIMIZE_PATH", "/api/v1/pricing/recommend")
os.environ.setdefault("TELEGRAM_ENABLED", "false")
os.environ.setdefault("RATE_LIMIT_ENABLED", "false")

import uvicorn
from sqlalchemy import select

import app.models  # noqa: F401
from app.core.security import hash_password
from app.database.base import Base
from app.database.connection import SessionLocal, engine
from app.models.category import Category
from app.models.user import Role, RoleName, User

ROLE_DESCRIPTIONS = {
    RoleName.ADMIN.value: "Full administrative access across the platform.",
    RoleName.STORE_MANAGER.value: "Manage products, pricing approvals, inventory, and surplus.",
    RoleName.STAFF.value: "Record sales, update stock, verify batches, and handle handovers.",
    RoleName.DONATION_PARTNER.value: "View eligible donations and manage acceptance/pickups.",
}

DEFAULT_CATEGORIES = [
    ("Bakery", "bakery", "Fresh baked goods, breads, and pastries"),
    ("Dairy", "dairy", "Milk, yogurt, cheese, and chilled dairy products"),
    ("Produce", "produce", "Fresh fruits and vegetables"),
    ("Vegetables", "vegetables", "Fresh vegetables and leafy greens"),
    ("Fruits", "fruits", "Fresh seasonal fruits"),
    ("Beverages", "beverages", "Juices, smoothies, and chilled drinks"),
    ("Prepared Meals", "prepared-meals", "Ready-to-eat meals and deli items"),
    ("Meat & Seafood", "meat-seafood", "Fresh meat, poultry, and seafood"),
]


def init_demo_database() -> None:
    """Create SQLite schema and seed RBAC roles, categories, and a demo admin account."""
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        for role_name, description in ROLE_DESCRIPTIONS.items():
            if db.scalar(select(Role).where(Role.name == role_name)) is None:
                db.add(Role(name=role_name, description=description))
        db.commit()

        for cat_name, cat_slug, cat_desc in DEFAULT_CATEGORIES:
            if db.scalar(select(Category).where(Category.name == cat_name)) is None:
                db.add(
                    Category(
                        name=cat_name,
                        slug=cat_slug,
                        description=cat_desc,
                        is_active=True,
                    )
                )
        db.commit()

        demo_email = os.getenv("DEMO_ADMIN_EMAIL", "admin@zynovate.ai").strip().lower()
        demo_password = os.getenv("DEMO_ADMIN_PASSWORD", "AdminDemo123!")
        if db.scalar(select(User).where(User.email == demo_email)) is None:
            admin_role = db.scalar(select(Role).where(Role.name == RoleName.ADMIN.value))
            db.add(
                User(
                    email=demo_email,
                    full_name="Zynovate Demo Admin",
                    hashed_password=hash_password(demo_password),
                    role_id=admin_role.id,
                    is_active=True,
                    notification_opt_in=True,
                )
            )
            db.commit()
    finally:
        db.close()


if __name__ == "__main__":
    init_demo_database()
    print("=" * 64)
    print("ZYNOVATE FreshPulse AI - SQLite Local Demonstration Mode")
    print(f"Database : {DEMO_DB_PATH}")
    print("Backend  : http://127.0.0.1:8000")
    print("Swagger  : http://127.0.0.1:8000/docs")
    print("ML/Price : http://127.0.0.1:8001")
    print("=" * 64)
    uvicorn.run("app.main:app", host="127.0.0.1", port=8000, reload=False)
