"""Tests for surplus assessment, donation lifecycle transitions, notifications, and WebSockets."""

from datetime import timedelta

from app.utils.datetime_utils import utc_now


def test_surplus_and_donation_full_workflow(client, sample_product_and_batch, manager_auth, staff_auth, partner_auth):
    product, batch = sample_product_and_batch
    _, manager_headers = manager_auth
    _, staff_headers = staff_auth
    partner_user, partner_headers = partner_auth

    # Assess surplus (batch expires in 10h < 24h near-expiry window and is verified)
    assess = client.post(
        "/api/v1/surplus/assess",
        json={"batch_id": batch["id"]},
        headers=staff_headers,
    )
    assert assess.status_code == 201
    surplus = assess.json()[0]
    assert surplus["donation_eligible"] is True

    # Register and verify partner
    reg = client.post(
        "/api/v1/partners",
        json={
            "organization_name": "City Food Rescue",
            "registration_number": "NGO-9001",
            "contact_person": "Priya Nair",
            "email": "rescue@cityngo.org",
            "phone": "+91-9876543210",
            "address": "42 Community Way",
            "pickup_capacity_kg": "50.00",
            "user_id": partner_user.id,
        },
        headers=partner_headers,
    )
    assert reg.status_code == 201
    partner_id = reg.json()["id"]

    # Cannot request donation to unverified partner
    unverified_req = client.post(
        "/api/v1/donations",
        json={"batch_id": batch["id"], "quantity": "5", "partner_id": partner_id},
        headers=staff_headers,
    )
    assert unverified_req.status_code == 409

    # Verify partner
    verified = client.post(f"/api/v1/partners/{partner_id}/verify", headers=manager_headers)
    assert verified.status_code == 200
    assert verified.json()["is_verified"] is True

    # Create AVAILABLE donation
    don = client.post(
        "/api/v1/donations",
        json={
            "batch_id": batch["id"],
            "quantity": "6.000",
            "surplus_record_id": surplus["id"],
        },
        headers=staff_headers,
    )
    assert don.status_code == 201
    don_id = don.json()["id"]
    assert don.json()["status"] == "AVAILABLE"

    # Invalid jump AVAILABLE -> HANDED_OVER must fail
    bad_jump = client.post(
        f"/api/v1/donations/{don_id}/handover",
        json={"handover_notes": "Premature"},
        headers=staff_headers,
    )
    assert bad_jump.status_code == 409

    # REQUESTED -> ACCEPTED -> COLLECTED -> HANDED_OVER
    assert client.post(
        f"/api/v1/donations/{don_id}/request",
        json={"partner_id": partner_id},
        headers=staff_headers,
    ).json()["status"] == "REQUESTED"

    assert client.post(
        f"/api/v1/donations/{don_id}/accept",
        headers=partner_headers,
    ).json()["status"] == "ACCEPTED"

    assert client.post(
        f"/api/v1/donations/{don_id}/schedule",
        json={"scheduled_pickup_at": (utc_now() + timedelta(hours=2)).isoformat()},
        headers=partner_headers,
    ).status_code == 200

    assert client.post(
        f"/api/v1/donations/{don_id}/collect",
        headers=partner_headers,
    ).json()["status"] == "COLLECTED"

    handover = client.post(
        f"/api/v1/donations/{don_id}/handover",
        json={"handover_notes": "Sealed containers handed over in good condition"},
        headers=staff_headers,
    )
    assert handover.status_code == 200
    assert handover.json()["status"] == "HANDED_OVER"

    # Inventory deducted from 20 -> 14
    inv = client.get(f"/api/v1/inventory?product_id={product['id']}", headers=staff_headers)
    assert inv.json()["items"][0]["available_quantity"] == "14.000"

    # Analytics reflects donated quantity
    overview = client.get("/api/v1/analytics/overview?period=daily", headers=staff_headers)
    assert overview.json()["measured"]["safely_donated_quantity"] == "6.000"


def test_notification_opt_out_and_telegram_disabled(client, staff_auth, partner_auth):
    _, staff_headers = staff_auth
    partner_user, partner_headers = partner_auth

    # Opt out partner user
    opt_out = client.patch(
        "/api/v1/users/me",
        json={"notification_opt_in": False},
        headers=partner_headers,
    )
    assert opt_out.status_code == 200

    promo = client.post(
        "/api/v1/notifications/send",
        json={
            "recipient_user_id": partner_user.id,
            "notification_type": "CUSTOMER_PROMO",
            "channel": "IN_APP",
            "title": "Flash Discount",
            "message": "50% off bakery items",
        },
        headers=staff_headers,
    )
    assert promo.status_code == 201
    assert promo.json()["delivery_status"] == "SKIPPED_OPT_OUT"

    # Telegram disabled logs SKIPPED_DISABLED without crashing or exposing secrets
    tg = client.post(
        "/api/v1/notifications/send",
        json={
            "notification_type": "SAFETY_ALERT",
            "channel": "TELEGRAM",
            "title": "Expiry Alert",
            "message": "Batch approaching cutoff",
        },
        headers=staff_headers,
    )
    assert tg.status_code == 201
    assert tg.json()["delivery_status"] == "SKIPPED_DISABLED"


def test_websocket_ping_pong(client):
    with client.websocket_connect("/ws?channel=inventory") as ws:
        ws.send_text("ping")
        msg = ws.receive_json()
        assert msg["event"] == "pong"
