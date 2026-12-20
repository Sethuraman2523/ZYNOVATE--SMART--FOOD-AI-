"""Phase 1-3 regression tests: security, BOLA, discard->surplus, rate limit, scheduler, WS broadcast, CORS, PostgreSQL concurrency."""

import asyncio
import json
import threading
import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from decimal import Decimal

import pytest
from pydantic import ValidationError
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.core.config import Settings, settings
from app.core.rate_limit import SlidingWindowRateLimiter
from app.core.security import create_access_token, hash_password
from app.main import app as fastapi_app
from app.models.batch import Batch, BatchStatus
from app.models.category import Category
from app.models.inventory import Inventory
from app.models.notification import Notification, NotificationChannel, NotificationType
from app.models.product import Product
from app.models.surplus import SurplusRecord, SurplusStatus
from app.models.user import Role, RoleName, User
from app.schemas.sale import SaleCreate, SaleItemCreate
from app.services.sales_service import create_sale
from app.services.scheduler_service import run_expiry_and_cutoff_scan
from app.utils.datetime_utils import utc_now
from app.websocket.manager import ws_manager


# ---------------------------------------------------------------------------
# Phase 1: Security Regression Tests
# ---------------------------------------------------------------------------

def test_production_rejects_placeholder_jwt_secret():
    with pytest.raises(ValidationError):
        Settings(
            ENVIRONMENT="production",
            JWT_SECRET_KEY="CHANGE_ME_TO_A_LONG_RANDOM_SECRET_KEY_AT_LEAST_32_CHARS",
        )
    with pytest.raises(ValidationError):
        Settings(
            ENVIRONMENT="production",
            JWT_SECRET_KEY="too_short_secret_1234",
        )
    valid = Settings(
        ENVIRONMENT="production",
        JWT_SECRET_KEY="a" * 48,
    )
    assert valid.is_production is True


def test_public_registration_blocks_privileged_roles(client):
    for role in ("ADMIN", "STORE_MANAGER"):
        resp = client.post(
            "/api/v1/auth/register",
            json={
                "email": f"{role.lower()}_attempt@example.com",
                "full_name": "Attempted Escalation",
                "password": "StrongPassword123!",
                "role": role,
            },
        )
        assert resp.status_code == 403

    # Non-privileged self-registration still works
    ok = client.post(
        "/api/v1/auth/register",
        json={
            "email": "legit_staff@example.com",
            "full_name": "Legit Staff",
            "password": "StrongPassword123!",
            "role": "STAFF",
        },
    )
    assert ok.status_code == 201
    assert ok.json()["user"]["role"] == "STAFF"


def test_partner_cross_tenant_bola_and_global_notification_guard(
    client, db_session, sample_product_and_batch, manager_auth, staff_auth
):
    _, manager_headers = manager_auth
    _, staff_headers = staff_auth
    _, batch = sample_product_and_batch

    partner_role = db_session.query(Role).filter(Role.name == RoleName.DONATION_PARTNER.value).first()

    def _mk_partner_user(email: str):
        u = User(
            email=email,
            full_name=email,
            hashed_password=hash_password("StrongPass123!"),
            role_id=partner_role.id,
            is_active=True,
            notification_opt_in=True,
        )
        db_session.add(u)
        db_session.flush()
        tok, _, _ = create_access_token(subject=u.id, role=RoleName.DONATION_PARTNER.value)
        return u, {"Authorization": f"Bearer {tok}"}

    user_a, headers_a = _mk_partner_user("partner_a@example.com")
    user_b, headers_b = _mk_partner_user("partner_b@example.com")

    # Partner A cannot register an org bound to Partner B's user_id
    spoof = client.post(
        "/api/v1/partners",
        json={
            "organization_name": "Spoof NGO",
            "registration_number": "NGO-SPOOF",
            "contact_person": "Bad Actor",
            "email": "spoof@example.org",
            "phone": "+91-1111111111",
            "address": "1 Spoof St",
            "user_id": user_b.id,
        },
        headers=headers_a,
    )
    assert spoof.status_code == 403

    # Partner A & B register their own organizations
    p_a = client.post(
        "/api/v1/partners",
        json={
            "organization_name": "Partner A NGO",
            "registration_number": "NGO-AAA",
            "contact_person": "Alice",
            "email": "alice@ngo-a.org",
            "phone": "+91-2222222222",
            "address": "1 Alpha Rd",
        },
        headers=headers_a,
    ).json()
    p_b = client.post(
        "/api/v1/partners",
        json={
            "organization_name": "Partner B NGO",
            "registration_number": "NGO-BBB",
            "contact_person": "Bob",
            "email": "bob@ngo-b.org",
            "phone": "+91-3333333333",
            "address": "2 Beta Rd",
        },
        headers=headers_b,
    ).json()

    # Partner A cannot view Partner B's record
    assert client.get(f"/api/v1/partners/{p_b['id']}", headers=headers_a).status_code == 403
    assert client.get(f"/api/v1/partners/{p_a['id']}", headers=headers_a).status_code == 200

    # Verify Partner B and create a donation requested specifically for Partner B
    client.post(f"/api/v1/partners/{p_b['id']}/verify", headers=manager_headers)
    don_b = client.post(
        "/api/v1/donations",
        json={"batch_id": batch["id"], "quantity": "3.000", "partner_id": p_b["id"]},
        headers=staff_headers,
    ).json()

    # Partner A MUST receive 403 on all access/mutation attempts against Partner B's donation
    assert client.get(f"/api/v1/donations/{don_b['id']}", headers=headers_a).status_code == 403
    assert client.get(f"/api/v1/donations?partner_id={p_b['id']}", headers=headers_a).status_code == 403
    assert client.post(f"/api/v1/donations/{don_b['id']}/accept", headers=headers_a).status_code == 403
    assert (
        client.post(
            f"/api/v1/donations/{don_b['id']}/reject",
            json={"reason": "Unauthorized attempt"},
            headers=headers_a,
        ).status_code
        == 403
    )
    assert (
        client.post(
            f"/api/v1/donations/{don_b['id']}/schedule",
            json={"scheduled_pickup_at": (utc_now() + timedelta(hours=2)).isoformat()},
            headers=headers_a,
        ).status_code
        == 403
    )
    assert client.post(f"/api/v1/donations/{don_b['id']}/collect", headers=headers_a).status_code == 403

    # Partner A's list view must NOT leak Partner B's donation
    list_a = client.get("/api/v1/donations", headers=headers_a).json()["items"]
    assert all(item["id"] != don_b["id"] for item in list_a)

    # Partner B CAN accept their own donation
    assert client.post(f"/api/v1/donations/{don_b['id']}/accept", headers=headers_b).status_code == 200

    # Non-admin user cannot mark global notification (recipient_user_id=None) as read
    global_notif = Notification(
        recipient_user_id=None,
        notification_type=NotificationType.SAFETY_ALERT.value,
        channel=NotificationChannel.IN_APP.value,
        title="Global Alert",
        message="Store-wide notice",
        delivery_status="SENT",
    )
    db_session.add(global_notif)
    db_session.flush()
    assert client.post(f"/api/v1/notifications/{global_notif.id}/read", headers=headers_a).status_code == 403
    assert client.post(f"/api/v1/notifications/{global_notif.id}/read", headers=manager_headers).status_code == 200


# ---------------------------------------------------------------------------
# Phase 2: Batch Discard -> SurplusRecord Data Integrity Test
# ---------------------------------------------------------------------------

def test_batch_discard_updates_surplus_record_atomically(
    client, db_session, sample_product_and_batch, staff_auth
):
    _, staff_headers = staff_auth
    _, batch = sample_product_and_batch

    # Assess surplus (batch has 20 units, near expiry)
    assess = client.post(
        "/api/v1/surplus/assess",
        json={"batch_id": batch["id"]},
        headers=staff_headers,
    )
    assert assess.status_code == 201
    surplus_id = assess.json()[0]["id"]

    # Partial discard of 5 units -> PARTIALLY_CLEARED, discarded_quantity = 5
    d1 = client.post(
        f"/api/v1/batches/{batch['id']}/discard",
        json={"quantity": "5.000", "reason": "Packaging torn"},
        headers=staff_headers,
    )
    assert d1.status_code == 200
    s1 = client.get(f"/api/v1/surplus/{surplus_id}", headers=staff_headers).json()
    assert s1["discarded_quantity"] == "5.000"
    assert s1["status"] == SurplusStatus.PARTIALLY_CLEARED.value

    # Discard remaining 15 units -> DISCARDED, donation_eligible=False, discarded_quantity = 20
    d2 = client.post(
        f"/api/v1/batches/{batch['id']}/discard",
        json={"quantity": "15.000", "reason": "Past quality threshold"},
        headers=staff_headers,
    )
    assert d2.status_code == 200
    s2 = client.get(f"/api/v1/surplus/{surplus_id}", headers=staff_headers).json()
    assert s2["discarded_quantity"] == "20.000"
    assert s2["status"] == SurplusStatus.DISCARDED.value
    assert s2["donation_eligible"] is False

    # Duplicate discard when remaining = 0 must fail cleanly with 409
    d3 = client.post(
        f"/api/v1/batches/{batch['id']}/discard",
        json={"quantity": "1.000", "reason": "Duplicate attempt"},
        headers=staff_headers,
    )
    assert d3.status_code == 409
    s3 = client.get(f"/api/v1/surplus/{surplus_id}", headers=staff_headers).json()
    assert s3["discarded_quantity"] == "20.000"


# ---------------------------------------------------------------------------
# Phase 3: Missing Automated Tests
# ---------------------------------------------------------------------------

def test_rate_limiter_returns_429(client, monkeypatch):
    monkeypatch.setattr(settings, "RATE_LIMIT_ENABLED", True)
    test_limiter = SlidingWindowRateLimiter(max_requests=2, window_seconds=60)
    monkeypatch.setattr("app.core.rate_limit.auth_rate_limiter", test_limiter)

    body = {"email": "nobody@example.com", "password": "wrongpassword"}
    assert client.post("/api/v1/auth/login", json=body).status_code == 401
    assert client.post("/api/v1/auth/login", json=body).status_code == 401
    blocked = client.post("/api/v1/auth/login", json=body)
    assert blocked.status_code == 429


def test_scheduler_state_transitions(db_session, sample_product_and_batch):
    product, _ = sample_product_and_batch
    now = utc_now()

    b = Batch(
        batch_code="SCHED-TRANS-01",
        product_id=product["id"],
        initial_quantity=Decimal("10.000"),
        remaining_quantity=Decimal("10.000"),
        original_price=Decimal("100.00"),
        current_price=Decimal("100.00"),
        expires_at=now + timedelta(hours=48),
        safe_selling_cutoff_at=now + timedelta(hours=46),
        status=BatchStatus.ACTIVE.value,
        is_safety_verified=True,
    )
    db_session.add(b)
    db_session.flush()

    # 1. Still well before near-expiry window -> stays ACTIVE
    res1 = run_expiry_and_cutoff_scan(db_session)
    assert b.status == BatchStatus.ACTIVE.value
    assert res1["near_expiry_updated"] == 0

    # 2. Enters NEAR_EXPIRY window (<24h left)
    b.expires_at = now + timedelta(hours=12)
    b.safe_selling_cutoff_at = now + timedelta(hours=10)
    db_session.flush()
    res2 = run_expiry_and_cutoff_scan(db_session)
    assert b.status == BatchStatus.NEAR_EXPIRY.value
    assert res2["near_expiry_updated"] == 1

    # 3. Past safe selling cutoff, not yet expired -> CUTOFF_REACHED + alert persisted
    b.safe_selling_cutoff_at = now - timedelta(minutes=5)
    b.expires_at = now + timedelta(minutes=30)
    db_session.flush()
    res3 = run_expiry_and_cutoff_scan(db_session)
    assert b.status == BatchStatus.CUTOFF_REACHED.value
    assert res3["cutoff_updated"] == 1

    # 4. Past expiry -> EXPIRED + safety alert persisted
    b.expires_at = now - timedelta(minutes=1)
    db_session.flush()
    res4 = run_expiry_and_cutoff_scan(db_session)
    assert b.status == BatchStatus.EXPIRED.value
    assert res4["expired_updated"] == 1

    alerts = (
        db_session.query(Notification)
        .filter(Notification.message.contains("SCHED-TRANS-01"))
        .all()
    )
    assert len(alerts) >= 2


def test_websocket_broadcast_delivery_multiple_clients(client):
    with client.websocket_connect("/ws?channel=inventory") as ws1, client.websocket_connect(
        "/ws?channel=all"
    ) as ws2:
        asyncio.run(
            ws_manager.broadcast(
                event_type="inventory.updated",
                data={"product_id": 99, "available_quantity": "12.000"},
                channel="inventory",
            )
        )
        msg1 = ws1.receive_json()
        msg2 = ws2.receive_json()
        assert msg1["event"] == "inventory.updated"
        assert msg1["data"]["product_id"] == 99
        assert msg2["event"] == "inventory.updated"
        assert msg2["data"]["available_quantity"] == "12.000"


def test_cors_preflight_headers(client):
    allowed_origin = settings.cors_origins_list[0]
    ok = client.options(
        "/api/v1/products",
        headers={
            "Origin": allowed_origin,
            "Access-Control-Request-Method": "GET",
            "Access-Control-Request-Headers": "Authorization, Content-Type",
        },
    )
    assert ok.status_code == 200
    assert ok.headers.get("access-control-allow-origin") == allowed_origin
    assert "GET" in ok.headers.get("access-control-allow-methods", "")

    disallowed = client.options(
        "/api/v1/products",
        headers={
            "Origin": "https://evil-untrusted.example",
            "Access-Control-Request-Method": "GET",
        },
    )
    assert "access-control-allow-origin" not in disallowed.headers


def test_postgresql_concurrent_stock_deduction_for_update():
    """Verify two parallel PostgreSQL sessions racing on the same batch prevent overselling."""
    if not settings.TEST_DATABASE_URL.startswith("postgresql"):
        pytest.skip("PostgreSQL concurrency test requires TEST_DATABASE_URL=postgresql...")

    pg_engine = create_engine(settings.TEST_DATABASE_URL, pool_pre_ping=True, future=True)
    SessionFactory = sessionmaker(bind=pg_engine, autoflush=False, autocommit=False, expire_on_commit=False)

    tag = uuid.uuid4().hex[:8]
    cat_id = prod_id = batch_id = user_id = None
    try:
        with SessionFactory() as setup_db:
            role = setup_db.query(Role).filter(Role.name == RoleName.STAFF.value).first()
            if role is None:
                role = Role(name=RoleName.STAFF.value, description="Staff")
                setup_db.add(role)
                setup_db.flush()
            user = User(
                email=f"conc_{tag}@example.com",
                full_name="Concurrency Tester",
                hashed_password=hash_password("StrongPass123!"),
                role_id=role.id,
                is_active=True,
            )
            cat = Category(name=f"ConcCat-{tag}", slug=f"conccat-{tag}")
            setup_db.add_all([user, cat])
            setup_db.flush()
            prod = Product(
                name=f"ConcProd-{tag}",
                sku=f"CONC-{tag.upper()}",
                category_id=cat.id,
                unit="unit",
                original_price=Decimal("50.00"),
                min_selling_price=Decimal("25.00"),
                max_discount_percent=Decimal("50.00"),
            )
            setup_db.add(prod)
            setup_db.flush()
            inv = Inventory(
                product_id=prod.id,
                total_quantity=Decimal("5.000"),
                available_quantity=Decimal("5.000"),
                reserved_quantity=Decimal("0.000"),
                low_stock_threshold=Decimal("1.000"),
            )
            now = utc_now()
            batch = Batch(
                batch_code=f"CONC-BATCH-{tag.upper()}",
                product_id=prod.id,
                initial_quantity=Decimal("5.000"),
                remaining_quantity=Decimal("5.000"),
                original_price=Decimal("50.00"),
                current_price=Decimal("50.00"),
                expires_at=now + timedelta(hours=10),
                safe_selling_cutoff_at=now + timedelta(hours=8),
                status=BatchStatus.ACTIVE.value,
                is_safety_verified=True,
            )
            setup_db.add_all([inv, batch])
            setup_db.commit()
            cat_id, prod_id, batch_id, user_id = cat.id, prod.id, batch.id, user.id

        barrier = threading.Barrier(2)

        def _attempt_sale(_: int) -> int:
            with SessionFactory() as s:
                barrier.wait(timeout=5.0)
                try:
                    create_sale(
                        s,
                        SaleCreate(items=[SaleItemCreate(batch_id=batch_id, quantity=Decimal("5.000"))]),
                        cashier_id=user_id,
                    )
                    return 201
                except Exception as exc:
                    s.rollback()
                    return getattr(exc, "status_code", 500)

        with ThreadPoolExecutor(max_workers=2) as pool:
            results = sorted(pool.map(_attempt_sale, [1, 2]))

        assert results == [201, 409], f"Expected exactly one success and one 409 conflict, got {results}"

        with SessionFactory() as verify_db:
            b = verify_db.get(Batch, batch_id)
            assert b.remaining_quantity == Decimal("0.000")
            assert b.status == BatchStatus.DEPLETED.value
    finally:
        # Clean up ONLY the uniquely tagged records created by this test
        if batch_id is not None:
            from app.models.audit_log import AuditLog
            from app.models.inventory import InventoryMovement
            from app.models.sale import Sale
            from app.models.sale_item import SaleItem

            with SessionFactory() as cleanup:
                sale_ids = [
                    r[0]
                    for r in cleanup.query(SaleItem.sale_id).filter(SaleItem.batch_id == batch_id).all()
                ]
                if sale_ids:
                    cleanup.query(SaleItem).filter(SaleItem.sale_id.in_(sale_ids)).delete(synchronize_session=False)
                    cleanup.query(Sale).filter(Sale.id.in_(sale_ids)).delete(synchronize_session=False)
                cleanup.query(InventoryMovement).filter(InventoryMovement.batch_id == batch_id).delete(synchronize_session=False)
                cleanup.query(AuditLog).filter(AuditLog.actor_id == user_id).delete(synchronize_session=False)
                cleanup.query(Batch).filter(Batch.id == batch_id).delete(synchronize_session=False)
                cleanup.query(Inventory).filter(Inventory.product_id == prod_id).delete(synchronize_session=False)
                cleanup.query(Product).filter(Product.id == prod_id).delete(synchronize_session=False)
                cleanup.query(Category).filter(Category.id == cat_id).delete(synchronize_session=False)
                cleanup.query(User).filter(User.id == user_id).delete(synchronize_session=False)
                cleanup.commit()
        pg_engine.dispose()


def test_phase4_optional_filters_and_sorting(client, sample_product_and_batch, staff_auth):
    _, staff_headers = staff_auth
    product, batch = sample_product_and_batch
    now = utc_now()

    # Sales filters: payment_method + date range
    client.post(
        "/api/v1/sales",
        json={"items": [{"batch_id": batch["id"], "quantity": "2.000"}], "payment_method": "UPI"},
        headers=staff_headers,
    )
    sales_upi = client.get(
        "/api/v1/sales",
        params={"payment_method": "upi", "date_from": (now - timedelta(hours=1)).isoformat()},
        headers=staff_headers,
    )
    assert sales_upi.status_code == 200
    assert sales_upi.json()["total"] == 1

    sales_cash = client.get("/api/v1/sales?payment_method=CASH", headers=staff_headers)
    assert sales_cash.status_code == 200
    assert sales_cash.json()["total"] == 0

    # Inventory filters: is_low_stock + search
    inv_search = client.get(
        f"/api/v1/inventory?search={product['sku']}&is_low_stock=false",
        headers=staff_headers,
    )
    assert inv_search.status_code == 200
    assert inv_search.json()["total"] == 1

    inv_low = client.get("/api/v1/inventory?is_low_stock=true", headers=staff_headers)
    assert inv_low.status_code == 200
    assert inv_low.json()["total"] == 0

    # Batch filters & sorting: is_safety_verified + sort_by + sort_order
    batches_sorted = client.get(
        "/api/v1/batches?is_safety_verified=true&sort_by=remaining_quantity&sort_order=desc",
        headers=staff_headers,
    )
    assert batches_sorted.status_code == 200
    assert batches_sorted.json()["total"] >= 1
    assert batches_sorted.json()["items"][0]["id"] == batch["id"]
