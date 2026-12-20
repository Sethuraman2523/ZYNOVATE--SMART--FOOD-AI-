"""Tests for sales transactions, food safety enforcement, ML & pricing integrations."""

from datetime import timedelta
from decimal import Decimal
from unittest.mock import AsyncMock, patch

from app.integrations.ml_client import MLPredictionResponse
from app.integrations.pricing_client import PricingOptimizationResponse
from app.utils.datetime_utils import utc_now


def test_sales_transaction_and_safety_enforcement(client, sample_product_and_batch, manager_auth, staff_auth):
    product, batch = sample_product_and_batch
    _, manager_headers = manager_auth
    _, staff_headers = staff_auth

    # Apply valid manual markdown price (70.00 -> 30% discount, within bounds)
    price_resp = client.post(
        "/api/v1/pricing/manual",
        json={
            "batch_id": batch["id"],
            "new_price": "70.00",
            "reason": "Evening clearance",
        },
        headers=manager_headers,
    )
    assert price_resp.status_code == 201

    # Record multi-unit sale
    sale_resp = client.post(
        "/api/v1/sales",
        json={
            "items": [{"batch_id": batch["id"], "quantity": "5.000"}],
            "payment_method": "CARD",
        },
        headers=staff_headers,
    )
    assert sale_resp.status_code == 201
    sale = sale_resp.json()
    assert sale["gross_amount"] == "500.00"
    assert sale["total_amount"] == "350.00"
    assert sale["markdown_revenue"] == "350.00"

    # Attempt overselling (remaining = 15)
    oversell = client.post(
        "/api/v1/sales",
        json={"items": [{"batch_id": batch["id"], "quantity": "16.000"}]},
        headers=staff_headers,
    )
    assert oversell.status_code == 409

    # Mark batch unsafe -> sales & markdown MUST be blocked
    unsafe = client.post(
        f"/api/v1/batches/{batch['id']}/mark-unsafe",
        json={"notes": "Temperature excursion detected"},
        headers=staff_headers,
    )
    assert unsafe.status_code == 200

    blocked_sale = client.post(
        "/api/v1/sales",
        json={"items": [{"batch_id": batch["id"], "quantity": "1.000"}]},
        headers=staff_headers,
    )
    assert blocked_sale.status_code == 409
    assert blocked_sale.json()["detail"]["code"] == "FOOD_SAFETY_VIOLATION"

    # Analytics reflects real DB sale
    overview = client.get("/api/v1/analytics/overview?period=daily", headers=staff_headers)
    assert overview.status_code == 200
    assert overview.json()["measured"]["total_units_sold"] == "5.000"
    assert overview.json()["measured"]["revenue_from_markdown_sales"] == "350.00"


def test_expired_and_unverified_batches_blocked(client, sample_product_and_batch, manager_auth, staff_auth):
    product, _ = sample_product_and_batch
    _, manager_headers = manager_auth
    _, staff_headers = staff_auth
    now = utc_now()

    unverified = client.post(
        "/api/v1/batches",
        json={
            "batch_code": "UNVER-01",
            "product_id": product["id"],
            "initial_quantity": "8",
            "expires_at": (now + timedelta(hours=5)).isoformat(),
            "safe_selling_cutoff_at": (now + timedelta(hours=4)).isoformat(),
            "is_safety_verified": False,
        },
        headers=staff_headers,
    )
    assert unverified.status_code == 201
    ub_id = unverified.json()["id"]

    # Unverified batch cannot enter markdown pricing
    blocked_md = client.post(
        "/api/v1/pricing/manual",
        json={"batch_id": ub_id, "new_price": "80.00", "reason": "Try markdown"},
        headers=manager_headers,
    )
    assert blocked_md.status_code == 409

    # Unverified batch cannot be donated
    blocked_don = client.post(
        "/api/v1/donations",
        json={"batch_id": ub_id, "quantity": "2"},
        headers=staff_headers,
    )
    assert blocked_don.status_code == 409


def test_ml_and_pricing_service_unavailable_no_fake_fallback(client, sample_product_and_batch, staff_auth):
    _, staff_headers = staff_auth
    _, batch = sample_product_and_batch

    # ML unconfigured must return 503 (never fake predictions!)
    pred_fail = client.post(
        "/api/v1/predictions",
        json={"batch_id": batch["id"], "prediction_horizon_hours": 6},
        headers=staff_headers,
    )
    assert pred_fail.status_code == 503
    assert pred_fail.json()["detail"]["code"] == "ML_SERVICE_UNAVAILABLE"

    # Pricing unconfigured must return 503 (never fake prices!)
    price_fail = client.post(
        "/api/v1/pricing/recommend",
        json={"batch_id": batch["id"], "predicted_demand_override": "8.000"},
        headers=staff_headers,
    )
    assert price_fail.status_code == 503
    assert price_fail.json()["detail"]["code"] == "PRICING_SERVICE_UNAVAILABLE"


def test_mocked_ml_and_pricing_approval_workflow_with_bounds(
    client, sample_product_and_batch, manager_auth, staff_auth
):
    _, manager_headers = manager_auth
    _, staff_headers = staff_auth
    _, batch = sample_product_and_batch
    now = utc_now()

    mock_ml_res = (
        MLPredictionResponse(
            predicted_demand=Decimal("8.000"),
            expected_surplus_quantity=Decimal("12.000"),
            prediction_horizon_hours=6,
            model_version="xgb-v1.2.0",
            prediction_timestamp=now,
        ),
        {"predicted_demand": 8.0, "expected_surplus_quantity": 12.0, "prediction_horizon_hours": 6, "model_version": "xgb-v1.2.0", "prediction_timestamp": now.isoformat()},
    )
    with patch("app.integrations.ml_client.MLClient.predict", new=AsyncMock(return_value=mock_ml_res)):
        pred_resp = client.post(
            "/api/v1/predictions",
            json={"batch_id": batch["id"], "prediction_horizon_hours": 6},
            headers=staff_headers,
        )
    assert pred_resp.status_code == 201
    pred_id = pred_resp.json()["id"]
    assert pred_resp.json()["predicted_demand"] == "8.000"

    # Out-of-bounds recommendation (below min_selling_price=40) must be rejected with 422
    bad_price_res = (
        PricingOptimizationResponse(
            recommended_price=Decimal("20.00"),
            discount_percentage=Decimal("80.00"),
            expected_sales=Decimal("20.000"),
            expected_revenue=Decimal("400.00"),
            expected_remaining_stock=Decimal("0.000"),
            optimization_timestamp=now,
        ),
        {},
    )
    with patch("app.integrations.pricing_client.PricingClient.optimize", new=AsyncMock(return_value=bad_price_res)):
        bad_rec = client.post(
            "/api/v1/pricing/recommend",
            json={"batch_id": batch["id"], "prediction_id": pred_id},
            headers=staff_headers,
        )
    assert bad_rec.status_code == 422

    # Valid recommendation (65.00) -> approve -> updates batch current_price
    good_price_res = (
        PricingOptimizationResponse(
            recommended_price=Decimal("65.00"),
            discount_percentage=Decimal("35.00"),
            expected_sales=Decimal("16.000"),
            expected_revenue=Decimal("1040.00"),
            expected_remaining_stock=Decimal("4.000"),
            optimization_timestamp=now,
            rationale="Optimal clearance price",
        ),
        {},
    )
    with patch("app.integrations.pricing_client.PricingClient.optimize", new=AsyncMock(return_value=good_price_res)):
        good_rec = client.post(
            "/api/v1/pricing/recommend",
            json={"batch_id": batch["id"], "prediction_id": pred_id},
            headers=staff_headers,
        )
    assert good_rec.status_code == 201
    ph_id = good_rec.json()["id"]

    # Staff cannot approve pricing
    assert (
        client.post(f"/api/v1/pricing/{ph_id}/approve", json={}, headers=staff_headers).status_code == 403
    )

    # Manager approves pricing
    approved = client.post(f"/api/v1/pricing/{ph_id}/approve", json={}, headers=manager_headers)
    assert approved.status_code == 200
    assert approved.json()["status"] == "APPROVED"
    assert approved.json()["approved_price"] == "65.00"
