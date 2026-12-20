"""Priority 5: End-to-end API coverage across Swagger/OpenAPI and all remaining routes."""

from datetime import timedelta
from decimal import Decimal
from unittest.mock import AsyncMock, patch

from app.integrations.ml_client import MLPredictionResponse
from app.utils.datetime_utils import utc_now


def test_swagger_redoc_openapi_and_health(client):
    assert client.get("/docs").status_code == 200
    assert client.get("/redoc").status_code == 200

    spec_resp = client.get("/openapi.json")
    assert spec_resp.status_code == 200
    spec = spec_resp.json()
    assert spec["info"]["title"] == "Zynovate FoodWise AI API"
    assert len(spec["paths"]) == 63

    # /health checks live PostgreSQL connectivity; returns 200 if reachable, 503 if not (never lies)
    health_resp = client.get("/health")
    assert health_resp.status_code in {200, 503}
    assert health_resp.json()["database"] in {"connected", "unavailable"}


def test_users_categories_products_remaining_endpoints(client, admin_auth, manager_auth, staff_auth):
    _, admin_headers = admin_auth
    _, manager_headers = manager_auth
    staff_user, staff_headers = staff_auth

    # Roles & users admin endpoints
    assert client.get("/api/v1/users/roles", headers=admin_headers).status_code == 200
    assert client.get("/api/v1/users/me", headers=staff_headers).status_code == 200
    assert client.get(f"/api/v1/users/{staff_user.id}", headers=admin_headers).status_code == 200
    upd_user = client.patch(
        f"/api/v1/users/{staff_user.id}",
        json={"full_name": "Updated Staff Name"},
        headers=admin_headers,
    )
    assert upd_user.status_code == 200
    assert upd_user.json()["full_name"] == "Updated Staff Name"

    # Categories CRUD
    cat = client.post("/api/v1/categories", json={"name": "Produce"}, headers=manager_headers)
    assert cat.status_code == 201
    cid = cat.json()["id"]
    assert client.get("/api/v1/categories", headers=staff_headers).status_code == 200
    assert client.get(f"/api/v1/categories/{cid}", headers=staff_headers).status_code == 200
    assert client.patch(f"/api/v1/categories/{cid}", json={"description": "Fresh"}, headers=manager_headers).status_code == 200
    assert client.delete(f"/api/v1/categories/{cid}", headers=manager_headers).status_code == 204

    # Products get by id
    cat2 = client.post("/api/v1/categories", json={"name": "Ready Meals"}, headers=manager_headers).json()
    prod = client.post(
        "/api/v1/products",
        json={
            "name": "Veg Wrap",
            "sku": "RM-01",
            "category_id": cat2["id"],
            "original_price": "120.00",
            "min_selling_price": "60.00",
            "max_discount_percent": "50.00",
        },
        headers=manager_headers,
    ).json()
    assert client.get(f"/api/v1/products/{prod['id']}", headers=staff_headers).status_code == 200


def test_inventory_batches_sales_predictions_surplus_donations_notifications_analytics(
    client, sample_product_and_batch, manager_auth, staff_auth, partner_auth
):
    product, batch = sample_product_and_batch
    _, manager_headers = manager_auth
    _, staff_headers = staff_auth
    partner_user, partner_headers = partner_auth
    now = utc_now()

    # Inventory remaining endpoints
    assert client.get("/api/v1/inventory/low-stock", headers=staff_headers).status_code == 200
    assert client.get(f"/api/v1/inventory/movements?batch_id={batch['id']}", headers=staff_headers).status_code == 200
    thresh = client.patch(
        f"/api/v1/inventory/{product['id']}/threshold",
        json={"low_stock_threshold": "25.000"},
        headers=manager_headers,
    )
    assert thresh.status_code == 200
    assert thresh.json()["is_low_stock"] is True

    # Batch remaining endpoints
    assert client.get("/api/v1/batches", headers=staff_headers).status_code == 200
    assert client.get("/api/v1/batches/near-expiry?hours=24", headers=staff_headers).status_code == 200
    assert client.get(f"/api/v1/batches/{batch['id']}", headers=staff_headers).status_code == 200
    assert client.patch(
        f"/api/v1/batches/{batch['id']}",
        json={"storage_location": "Shelf B2"},
        headers=manager_headers,
    ).status_code == 200
    assert client.get(f"/api/v1/batches/{batch['id']}/safety", headers=staff_headers).json()["can_sell"] is True

    # Create unverified batch and verify it via /verify
    b2 = client.post(
        "/api/v1/batches",
        json={
            "batch_code": "BATCH-VERIFY-02",
            "product_id": product["id"],
            "initial_quantity": "10.000",
            "expires_at": (now + timedelta(hours=8)).isoformat(),
            "safe_selling_cutoff_at": (now + timedelta(hours=6)).isoformat(),
            "is_safety_verified": False,
        },
        headers=staff_headers,
    ).json()
    ver = client.post(f"/api/v1/batches/{b2['id']}/verify", json={"notes": "Seal intact"}, headers=staff_headers)
    assert ver.status_code == 200
    assert ver.json()["is_safety_verified"] is True

    # Discard partial stock from b2
    disc = client.post(
        f"/api/v1/batches/{b2['id']}/discard",
        json={"quantity": "2.000", "reason": "Crushed loaf"},
        headers=staff_headers,
    )
    assert disc.status_code == 200
    assert disc.json()["remaining_quantity"] == "8.000"

    # Sales + list + get + reports
    sale = client.post(
        "/api/v1/sales",
        json={"items": [{"batch_id": batch["id"], "quantity": "3.000"}], "payment_method": "UPI"},
        headers=staff_headers,
    ).json()
    assert client.get("/api/v1/sales", headers=staff_headers).status_code == 200
    assert client.get(f"/api/v1/sales/{sale['id']}", headers=staff_headers).status_code == 200
    assert client.get("/api/v1/sales/reports/by-product?days=7", headers=staff_headers).status_code == 200
    assert client.get("/api/v1/sales/reports/summary?granularity=daily&days=7", headers=staff_headers).status_code == 200

    # Predictions list + get (mocked strictly for automated test)
    mock_ml = (
        MLPredictionResponse(
            predicted_demand=Decimal("5.000"),
            expected_surplus_quantity=Decimal("12.000"),
            prediction_horizon_hours=6,
            model_version="mock-test-v1",
            prediction_timestamp=now,
        ),
        {"predicted_demand": 5.0, "expected_surplus_quantity": 12.0, "prediction_horizon_hours": 6, "model_version": "mock-test-v1", "prediction_timestamp": now.isoformat()},
    )
    with patch("app.integrations.ml_client.MLClient.predict", new=AsyncMock(return_value=mock_ml)):
        pred = client.post(
            "/api/v1/predictions",
            json={"batch_id": batch["id"], "prediction_horizon_hours": 6},
            headers=staff_headers,
        ).json()
    assert client.get("/api/v1/predictions", headers=staff_headers).status_code == 200
    assert client.get(f"/api/v1/predictions/{pred['id']}", headers=staff_headers).status_code == 200

    # Surplus list / eligible / get
    surplus_list = client.post("/api/v1/surplus/assess", json={}, headers=staff_headers).json()
    assert len(surplus_list) >= 1
    assert client.get("/api/v1/surplus", headers=staff_headers).status_code == 200
    assert client.get("/api/v1/surplus/eligible", headers=partner_headers).status_code == 200
    assert client.get(f"/api/v1/surplus/{surplus_list[0]['id']}", headers=staff_headers).status_code == 200

    # Partners remaining endpoints
    partner = client.post(
        "/api/v1/partners",
        json={
            "organization_name": "Hope Kitchen",
            "registration_number": "NGO-777",
            "contact_person": "Sam Lee",
            "email": "hope@example.org",
            "phone": "+91-9000011111",
            "address": "10 Main Road",
            "user_id": partner_user.id,
        },
        headers=partner_headers,
    ).json()
    assert client.get("/api/v1/partners", headers=staff_headers).status_code == 200
    assert client.get(f"/api/v1/partners/{partner['id']}", headers=partner_headers).status_code == 200
    assert client.patch(f"/api/v1/partners/{partner['id']}", json={"phone": "+91-9000022222"}, headers=manager_headers).status_code == 200
    assert client.post(f"/api/v1/partners/{partner['id']}/verify", headers=manager_headers).status_code == 200

    # Donations remaining endpoints (available, list, get, reject, cancel)
    d1 = client.post("/api/v1/donations", json={"batch_id": batch["id"], "quantity": "2.000"}, headers=staff_headers).json()
    assert client.get("/api/v1/donations/available", headers=partner_headers).status_code == 200
    assert client.get("/api/v1/donations", headers=partner_headers).status_code == 200
    assert client.get(f"/api/v1/donations/{d1['id']}", headers=partner_headers).status_code == 200
    assert client.post(
        f"/api/v1/donations/{d1['id']}/cancel",
        json={"reason": "Sold at store"},
        headers=staff_headers,
    ).json()["status"] == "CANCELLED"

    d2 = client.post(
        "/api/v1/donations",
        json={"batch_id": batch["id"], "quantity": "2.000", "partner_id": partner["id"]},
        headers=staff_headers,
    ).json()
    assert client.post(
        f"/api/v1/donations/{d2['id']}/reject",
        json={"reason": "Van full"},
        headers=partner_headers,
    ).json()["status"] == "REJECTED"

    # Notifications remaining endpoints (broadcast, list, read)
    bc = client.post(
        "/api/v1/notifications/broadcast-partners?title=Surplus&message=Pickup%20open",
        headers=staff_headers,
    )
    assert bc.status_code == 201
    assert len(bc.json()) == 1
    notif_id = bc.json()[0]["id"]
    assert client.get("/api/v1/notifications", headers=partner_headers).status_code == 200
    read_resp = client.post(f"/api/v1/notifications/{notif_id}/read", headers=partner_headers)
    assert read_resp.status_code == 200
    assert read_resp.json()["is_read"] is True

    # Analytics summary (daily, weekly, monthly)
    for gran in ("daily", "weekly", "monthly"):
        summ = client.get(f"/api/v1/analytics/summary?granularity={gran}&days=30", headers=manager_headers)
        assert summ.status_code == 200
        assert summ.json()["granularity"] == gran
