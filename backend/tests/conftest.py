"""Pytest fixtures for Zynovate FoodWise AI backend.

By default, tests run against TEST_DATABASE_URL (PostgreSQL).
For offline unit verification when PostgreSQL credentials are not yet configured,
set USE_SQLITE_FOR_UNIT_TESTS=1 explicitly to run against an isolated in-memory
SQLite database. Production code NEVER falls back to SQLite.
"""

import os
from datetime import timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

os.environ.setdefault("SCHEDULER_ENABLED", "false")
os.environ.setdefault("RATE_LIMIT_ENABLED", "false")
os.environ["TELEGRAM_ENABLED"] = "false"
os.environ["PRICING_SERVICE_BASE_URL"] = ""

from app.core.config import settings
from app.core.security import create_access_token, hash_password
from app.database.base import Base
from app.database.connection import get_db
from app.main import app as fastapi_app
import app.models  # noqa: F401
from app.models.user import Role, RoleName, User
from app.utils.datetime_utils import utc_now


USE_SQLITE = os.getenv("USE_SQLITE_FOR_UNIT_TESTS", "0") == "1"


@pytest.fixture(scope="session")
def test_engine():
    if USE_SQLITE:
        engine = create_engine(
            "sqlite:///:memory:",
            connect_args={"check_same_thread": False},
            poolclass=StaticPool,
            future=True,
        )
    else:
        engine = create_engine(settings.TEST_DATABASE_URL, pool_pre_ping=True, future=True)
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    yield engine
    Base.metadata.drop_all(bind=engine)
    engine.dispose()


@pytest.fixture()
def db_session(test_engine):
    connection = test_engine.connect()
    transaction = connection.begin()
    TestingSessionLocal = sessionmaker(
        bind=connection,
        autoflush=False,
        autocommit=False,
        expire_on_commit=False,
    )
    session = TestingSessionLocal()
    try:
        # Ensure all 4 roles exist inside the isolated test transaction
        for rname in RoleName:
            if session.query(Role).filter(Role.name == rname.value).first() is None:
                session.add(Role(name=rname.value, description=f"{rname.value} role"))
        session.flush()
        yield session
    finally:
        session.close()
        transaction.rollback()
        connection.close()


@pytest.fixture()
def client(db_session):
    def _override_get_db():
        yield db_session

    fastapi_app.dependency_overrides[get_db] = _override_get_db
    with TestClient(fastapi_app) as test_client:
        yield test_client
    fastapi_app.dependency_overrides.clear()


def create_user_with_token(db_session, email: str, role: RoleName, password: str = "StrongPass123!"):
    role_obj = db_session.query(Role).filter(Role.name == role.value).first()
    user = User(
        email=email,
        full_name=f"Test {role.value}",
        hashed_password=hash_password(password),
        role_id=role_obj.id,
        is_active=True,
        notification_opt_in=True,
    )
    db_session.add(user)
    db_session.flush()
    token, _, _ = create_access_token(subject=user.id, role=role.value)
    return user, {"Authorization": f"Bearer {token}"}


@pytest.fixture()
def admin_auth(db_session):
    return create_user_with_token(db_session, "admin@example.com", RoleName.ADMIN)


@pytest.fixture()
def manager_auth(db_session):
    return create_user_with_token(db_session, "manager@example.com", RoleName.STORE_MANAGER)


@pytest.fixture()
def staff_auth(db_session):
    return create_user_with_token(db_session, "staff@example.com", RoleName.STAFF)


@pytest.fixture()
def partner_auth(db_session):
    return create_user_with_token(db_session, "partner@example.com", RoleName.DONATION_PARTNER)


@pytest.fixture()
def sample_product_and_batch(client, manager_auth, staff_auth):
    _, manager_headers = manager_auth
    _, staff_headers = staff_auth

    cat_resp = client.post(
        "/api/v1/categories",
        json={"name": "Bakery", "description": "Fresh baked goods"},
        headers=manager_headers,
    )
    assert cat_resp.status_code == 201
    category_id = cat_resp.json()["id"]

    prod_resp = client.post(
        "/api/v1/products",
        json={
            "name": "Sourdough Loaf",
            "sku": "BAK-001",
            "category_id": category_id,
            "unit": "loaf",
            "original_price": "100.00",
            "min_selling_price": "40.00",
            "max_discount_percent": "60.00",
            "storage_info": "Room temp, dry shelf",
            "default_safe_cutoff_minutes": 60,
            "low_stock_threshold": "5.000",
        },
        headers=manager_headers,
    )
    assert prod_resp.status_code == 201
    product = prod_resp.json()

    now = utc_now()
    batch_resp = client.post(
        "/api/v1/batches",
        json={
            "batch_code": "BATCH-SRD-001",
            "product_id": product["id"],
            "initial_quantity": "20.000",
            "unit_cost": "35.00",
            "expires_at": (now + timedelta(hours=10)).isoformat(),
            "safe_selling_cutoff_at": (now + timedelta(hours=8)).isoformat(),
            "is_safety_verified": True,
        },
        headers=staff_headers,
    )
    assert batch_resp.status_code == 201
    batch = batch_resp.json()
    return product, batch
