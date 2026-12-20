"""Isolated contract and failure-mode tests for Telegram, ML, and Dynamic Pricing integrations.

NOTE: Mocked HTTP responses are used strictly in automated unit tests to verify
parsing, validation, boundary enforcement, and error handling. They are never used
as production predictions or pricing recommendations.
"""

from datetime import timedelta
from decimal import Decimal
from unittest.mock import AsyncMock, MagicMock, patch

import httpx
import pytest

from app.integrations.ml_client import MLClient, MLPredictionRequest, MLServiceError
from app.integrations.pricing_client import (
    PricingClient,
    PricingOptimizationRequest,
    PricingServiceError,
)
from app.integrations.telegram_client import TelegramClient
from app.models.notification import NotificationChannel, NotificationType
from app.services.notification_service import NotificationService
from app.utils.datetime_utils import utc_now


# ---------------------------------------------------------------------------
# Priority 2: Telegram Bot API Contract & Error Handling
# ---------------------------------------------------------------------------

def test_telegram_client_disabled_and_missing_credentials():
    client_disabled = TelegramClient(enabled=False, bot_token="secret-token")
    res = client_disabled.send_message("12345", "Test")
    assert res.sent is False
    assert res.disabled is True
    assert "secret-token" not in (res.error_message or "")

    client_no_token = TelegramClient(enabled=True, bot_token="")
    res2 = client_no_token.send_message("12345", "Test")
    assert res2.sent is False
    assert res2.disabled is True

    client_no_chat = TelegramClient(enabled=True, bot_token="fake-test-token")
    res3 = client_no_chat.send_message("", "Test")
    assert res3.sent is False
    assert res3.disabled is False
    assert "chat ID" in (res3.error_message or "")


def test_telegram_client_http_outcomes_never_leak_token():
    secret = "TEST_ONLY_SECRET_BOT_TOKEN_999"
    tg = TelegramClient(enabled=True, bot_token=secret, api_base_url="https://api.telegram.org")

    # Success response
    ok_resp = MagicMock(status_code=200)
    ok_resp.json.return_value = {"ok": True, "result": {"message_id": 42}}
    with patch("httpx.Client.post", return_value=ok_resp):
        r = tg.send_message("12345", "Hello")
        assert r.sent is True
        assert r.external_message_id == "42"

    # ok=false response
    rej_resp = MagicMock(status_code=200)
    rej_resp.json.return_value = {"ok": False, "description": "Bad Request: chat not found"}
    with patch("httpx.Client.post", return_value=rej_resp):
        r = tg.send_message("12345", "Hello")
        assert r.sent is False
        assert "chat not found" in (r.error_message or "")

    # HTTP 401 unauthorized - MUST NOT leak token
    unauth_resp = MagicMock(status_code=401)
    with patch("httpx.Client.post", return_value=unauth_resp):
        r = tg.send_message("12345", "Hello")
        assert r.sent is False
        assert r.error_message == "Telegram API returned HTTP 401."
        assert secret not in r.error_message

    # Timeout
    with patch("httpx.Client.post", side_effect=httpx.TimeoutException("timeout")):
        r = tg.send_message("12345", "Hello")
        assert r.sent is False
        assert "timed out" in (r.error_message or "").lower()

    # Connection error
    with patch("httpx.Client.post", side_effect=httpx.ConnectError("down")):
        r = tg.send_message("12345", "Hello")
        assert r.sent is False
        assert "could not be reached" in (r.error_message or "").lower()

    # Invalid JSON
    bad_json_resp = MagicMock(status_code=200)
    bad_json_resp.json.side_effect = ValueError("bad json")
    with patch("httpx.Client.post", return_value=bad_json_resp):
        r = tg.send_message("12345", "Hello")
        assert r.sent is False
        assert "invalid json" in (r.error_message or "").lower()


def test_notification_service_telegram_default_chat_and_failure_logging(db_session, monkeypatch):
    monkeypatch.setattr("app.services.notification_service.settings.TELEGRAM_DEFAULT_CHAT_ID", "store-chat-100")

    mock_tg = MagicMock()
    mock_tg.enabled = True
    mock_tg.send_message.return_value = MagicMock(
        sent=True, disabled=False, external_message_id="777", error_message=None
    )
    service = NotificationService(telegram_client=mock_tg)
    notif = service.send_notification(
        db_session,
        notification_type=NotificationType.SAFETY_ALERT,
        channel=NotificationChannel.TELEGRAM,
        title="Cutoff Alert",
        message="Batch approaching cutoff",
    )
    assert notif.delivery_status == "SENT"
    assert notif.external_message_id == "777"
    mock_tg.send_message.assert_called_once()
    assert mock_tg.send_message.call_args.args[0] == "store-chat-100"

    # Simulate failed Telegram delivery -> persisted as FAILED with error_message
    mock_tg.send_message.return_value = MagicMock(
        sent=False, disabled=False, external_message_id=None, error_message="Telegram API returned HTTP 429."
    )
    failed = service.send_notification(
        db_session,
        notification_type=NotificationType.NEAR_EXPIRY,
        channel=NotificationChannel.TELEGRAM,
        title="Retry Alert",
        message="Rate limited",
    )
    assert failed.delivery_status == "FAILED"
    assert failed.error_message == "Telegram API returned HTTP 429."


# ---------------------------------------------------------------------------
# Priority 3: ML Client Integration Contract & Failure Modes
# ---------------------------------------------------------------------------

def _sample_ml_payload() -> MLPredictionRequest:
    return MLPredictionRequest(
        product_id=1,
        batch_id=1,
        current_quantity=20.0,
        original_price=100.0,
        current_price=100.0,
        historical_sales=[{"date": "2026-12-19", "quantity_sold": 10.0, "avg_price": 95.0}],
        hour_of_day=15,
        day_of_week=6,
        remaining_shelf_life_hours=8.0,
        prediction_horizon_hours=6,
        discount_history=[],
    )


@pytest.mark.asyncio
async def test_ml_client_error_modes():
    payload = _sample_ml_payload()

    # Unconfigured / disabled
    with pytest.raises(MLServiceError) as exc:
        await MLClient(base_url="", enabled=True).predict(payload)
    assert exc.value.status_code == 503

    ml = MLClient(base_url="http://ml-service.example", enabled=True, timeout_seconds=2.0)

    # Timeout -> 504
    with patch("httpx.AsyncClient.post", new=AsyncMock(side_effect=httpx.TimeoutException("t"))):
        with pytest.raises(MLServiceError) as exc:
            await ml.predict(payload)
        assert exc.value.status_code == 504

    # Connection error -> 503
    with patch("httpx.AsyncClient.post", new=AsyncMock(side_effect=httpx.ConnectError("down"))):
        with pytest.raises(MLServiceError) as exc:
            await ml.predict(payload)
        assert exc.value.status_code == 503

    # Server 500 -> 503
    r500 = MagicMock(status_code=500)
    with patch("httpx.AsyncClient.post", new=AsyncMock(return_value=r500)):
        with pytest.raises(MLServiceError) as exc:
            await ml.predict(payload)
        assert exc.value.status_code == 503

    # Client 400 -> 502
    r400 = MagicMock(status_code=400)
    with patch("httpx.AsyncClient.post", new=AsyncMock(return_value=r400)):
        with pytest.raises(MLServiceError) as exc:
            await ml.predict(payload)
        assert exc.value.status_code == 502

    # Invalid JSON -> 502
    r_bad_json = MagicMock(status_code=200)
    r_bad_json.json.side_effect = ValueError("not json")
    with patch("httpx.AsyncClient.post", new=AsyncMock(return_value=r_bad_json)):
        with pytest.raises(MLServiceError) as exc:
            await ml.predict(payload)
        assert exc.value.status_code == 502

    # Contract mismatch (negative demand & missing model_version) -> 502
    r_bad_schema = MagicMock(status_code=200)
    r_bad_schema.json.return_value = {"predicted_demand": -5.0}
    with patch("httpx.AsyncClient.post", new=AsyncMock(return_value=r_bad_schema)):
        with pytest.raises(MLServiceError) as exc:
            await ml.predict(payload)
        assert exc.value.status_code == 502

    # Valid contract response
    valid_body = {
        "predicted_demand": 7.5,
        "expected_surplus_quantity": 12.5,
        "prediction_horizon_hours": 6,
        "model_version": "lgbm-v2.0.0",
        "prediction_timestamp": utc_now().isoformat(),
    }
    r_ok = MagicMock(status_code=200)
    r_ok.json.return_value = valid_body
    with patch("httpx.AsyncClient.post", new=AsyncMock(return_value=r_ok)):
        parsed, raw = await ml.predict(payload)
        assert parsed.predicted_demand == Decimal("7.5")
        assert parsed.model_version == "lgbm-v2.0.0"
        assert raw == valid_body


# ---------------------------------------------------------------------------
# Priority 4: Dynamic Pricing Client Contract, Error Modes & Reject/Block
# ---------------------------------------------------------------------------

def _sample_pricing_payload() -> PricingOptimizationRequest:
    return PricingOptimizationRequest(
        product_id=1,
        batch_id=1,
        predicted_demand=8.0,
        current_stock=20.0,
        original_price=100.0,
        current_price=100.0,
        remaining_shelf_life_hours=8.0,
        min_approved_price=40.0,
        max_discount_percent=60.0,
    )


@pytest.mark.asyncio
async def test_pricing_client_error_modes():
    payload = _sample_pricing_payload()

    with pytest.raises(PricingServiceError) as exc:
        await PricingClient(base_url="", enabled=True).optimize(payload)
    assert exc.value.status_code == 503

    pc = PricingClient(
        base_url="http://pricing.example",
        optimize_path="/optimize",
        enabled=True,
        timeout_seconds=2.0,
    )

    with patch("httpx.AsyncClient.post", new=AsyncMock(side_effect=httpx.TimeoutException("t"))):
        with pytest.raises(PricingServiceError) as exc:
            await pc.optimize(payload)
        assert exc.value.status_code == 504

    with patch("httpx.AsyncClient.post", new=AsyncMock(side_effect=httpx.ConnectError("down"))):
        with pytest.raises(PricingServiceError) as exc:
            await pc.optimize(payload)
        assert exc.value.status_code == 503

    r503 = MagicMock(status_code=503)
    with patch("httpx.AsyncClient.post", new=AsyncMock(return_value=r503)):
        with pytest.raises(PricingServiceError) as exc:
            await pc.optimize(payload)
        assert exc.value.status_code == 503

    r_bad_schema = MagicMock(status_code=200)
    r_bad_schema.json.return_value = {"recommended_price": 65.0, "discount_percentage": 150.0}
    with patch("httpx.AsyncClient.post", new=AsyncMock(return_value=r_bad_schema)):
        with pytest.raises(PricingServiceError) as exc:
            await pc.optimize(payload)
        assert exc.value.status_code == 502

    valid_body = {
        "recommended_price": 72.0,
        "discount_percentage": 28.0,
        "expected_sales": 15.0,
        "expected_revenue": 1080.0,
        "expected_remaining_stock": 5.0,
        "optimization_timestamp": utc_now().isoformat(),
        "rationale": "Mock test rationale",
    }
    r_ok = MagicMock(status_code=200)
    r_ok.json.return_value = valid_body
    with patch("httpx.AsyncClient.post", new=AsyncMock(return_value=r_ok)):
        parsed, _ = await pc.optimize(payload)
        assert parsed.recommended_price == Decimal("72.0")
        assert parsed.discount_percentage == Decimal("28.0")


def test_pricing_reject_and_auto_block_on_safety_violation(
    client, sample_product_and_batch, manager_auth, staff_auth
):
    from app.integrations.pricing_client import PricingOptimizationResponse

    _, manager_headers = manager_auth
    _, staff_headers = staff_auth
    _, batch = sample_product_and_batch
    now = utc_now()

    mock_rec = (
        PricingOptimizationResponse(
            recommended_price=Decimal("75.00"),
            discount_percentage=Decimal("25.00"),
            expected_sales=Decimal("14.000"),
            expected_revenue=Decimal("1050.00"),
            expected_remaining_stock=Decimal("6.000"),
            optimization_timestamp=now,
        ),
        {},
    )
    with patch("app.integrations.pricing_client.PricingClient.optimize", new=AsyncMock(return_value=mock_rec)):
        rec1 = client.post(
            "/api/v1/pricing/recommend",
            json={"batch_id": batch["id"], "predicted_demand_override": "10.000"},
            headers=staff_headers,
        )
        assert rec1.status_code == 201
        rec1_id = rec1.json()["id"]

        rec2 = client.post(
            "/api/v1/pricing/recommend",
            json={"batch_id": batch["id"], "predicted_demand_override": "10.000"},
            headers=staff_headers,
        )
        assert rec2.status_code == 201
        rec2_id = rec2.json()["id"]

    # Manager rejects rec1
    rej = client.post(
        f"/api/v1/pricing/{rec1_id}/reject",
        json={"rejection_reason": "Weekend demand expected higher"},
        headers=manager_headers,
    )
    assert rej.status_code == 200
    assert rej.json()["status"] == "REJECTED"

    # Recall batch BEFORE approving rec2 -> must AUTO_BLOCK_SAFETY
    recall = client.post(
        f"/api/v1/batches/{batch['id']}/recall",
        json={"notes": "Supplier quality notice"},
        headers=manager_headers,
    )
    assert recall.status_code == 200

    blocked = client.post(f"/api/v1/pricing/{rec2_id}/approve", json={}, headers=manager_headers)
    assert blocked.status_code == 409
    assert blocked.json()["detail"]["code"] == "FOOD_SAFETY_VIOLATION"

    # Verify history recorded AUTO_BLOCKED_SAFETY
    hist = client.get(f"/api/v1/pricing/history?batch_id={batch['id']}", headers=staff_headers)
    assert hist.status_code == 200
    statuses = {row["id"]: row["status"] for row in hist.json()["items"]}
    assert statuses[rec1_id] == "REJECTED"
    assert statuses[rec2_id] == "AUTO_BLOCKED_SAFETY"

    # Exceeds original price rejected
    unexpired_batch = client.post(
        "/api/v1/batches",
        json={
            "batch_code": "BATCH-PRICE-BOUNDS",
            "product_id": batch["product_id"],
            "initial_quantity": "10",
            "expires_at": (now + timedelta(hours=12)).isoformat(),
            "safe_selling_cutoff_at": (now + timedelta(hours=10)).isoformat(),
            "is_safety_verified": True,
        },
        headers=staff_headers,
    ).json()
    too_high = client.post(
        "/api/v1/pricing/manual",
        json={"batch_id": unexpired_batch["id"], "new_price": "150.00", "reason": "Invalid markup"},
        headers=manager_headers,
    )
    assert too_high.status_code == 422

    # Exceeds max_discount_percent even when above min_selling_price
    tight_cat = client.post("/api/v1/categories", json={"name": "Tight Margin"}, headers=manager_headers).json()
    tight_prod = client.post(
        "/api/v1/products",
        json={
            "name": "Artisan Cheese",
            "sku": "CHZ-001",
            "category_id": tight_cat["id"],
            "original_price": "100.00",
            "min_selling_price": "40.00",
            "max_discount_percent": "30.00",
        },
        headers=manager_headers,
    ).json()
    tight_batch = client.post(
        "/api/v1/batches",
        json={
            "batch_code": "BATCH-CHZ-001",
            "product_id": tight_prod["id"],
            "initial_quantity": "10",
            "expires_at": (now + timedelta(hours=12)).isoformat(),
            "safe_selling_cutoff_at": (now + timedelta(hours=10)).isoformat(),
            "is_safety_verified": True,
        },
        headers=staff_headers,
    ).json()
    # 60.00 >= min_selling_price (40.00), but 40% discount > max_discount_percent (30%)
    too_discounted = client.post(
        "/api/v1/pricing/manual",
        json={"batch_id": tight_batch["id"], "new_price": "60.00", "reason": "Exceeds max discount"},
        headers=manager_headers,
    )
    assert too_discounted.status_code == 422
    assert "maximum allowed discount" in too_discounted.json()["detail"].lower()


@pytest.mark.asyncio
async def test_dynamic_pricing_recommend_adapter_and_safety_block():
    """Verify adapter compatibility with Member 4's dynamic_pricing API schema."""
    pc = PricingClient(
        base_url="http://127.0.0.1:8002",
        optimize_path="/api/v1/pricing/recommend",
        enabled=True,
        timeout_seconds=5.0,
    )
    req = PricingOptimizationRequest(
        product_id=1,
        batch_id=10,
        predicted_demand=50.0,
        current_stock=100.0,
        original_price=100.0,
        current_price=100.0,
        remaining_shelf_life_hours=24.0,
        min_approved_price=50.0,
        max_discount_percent=30.0,
        product_name="Sourdough Bread Loaf",
        expiry_datetime="2026-12-21 12:00:00",
        safe_cutoff_hours=4.0,
        current_time="2026-12-20 12:00:00",
    )

    body_sent = pc._build_request_body(req)
    assert body_sent["product_name"] == "Sourdough Bread Loaf"
    assert body_sent["cost_price"] == 50.0
    assert body_sent["available_stock"] == 100
    assert max(body_sent["discount_percentages"]) <= 30.0

    ok_resp = MagicMock(status_code=200)
    ok_resp.json.return_value = {
        "product_name": "Sourdough Bread Loaf",
        "original_price": 100.0,
        "recommended_selling_price": 90.0,
        "discount_percentage": 10.0,
        "expected_sales": 58,
        "expected_revenue": 5220.0,
        "expected_profit": 2320.0,
        "expected_surplus_quantity": 50,
        "remaining_stock_after_pricing": 42,
        "food_safety_status": "SAFE",
        "selling_status": "SELL",
        "demand_source": "direct_input",
        "reason": "Optimal discount.",
    }
    with patch("httpx.AsyncClient.post", new=AsyncMock(return_value=ok_resp)):
        parsed, _ = await pc.optimize(req)
        assert parsed.recommended_price == Decimal("90.0")
        assert parsed.discount_percentage == Decimal("10.0")
        assert parsed.expected_remaining_stock == Decimal("42")
        assert parsed.metadata["selling_status"] == "SELL"

    blocked_resp = MagicMock(status_code=200)
    blocked_resp.json.return_value = {
        "recommended_selling_price": None,
        "food_safety_status": "UNSAFE",
        "selling_status": "DO_NOT_SELL",
        "reason": "Inside safe cutoff.",
    }
    with patch("httpx.AsyncClient.post", new=AsyncMock(return_value=blocked_resp)):
        with pytest.raises(PricingServiceError) as exc:
            await pc.optimize(req)
        assert exc.value.status_code == 409
