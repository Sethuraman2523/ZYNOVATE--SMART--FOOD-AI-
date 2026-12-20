"""Tests for product CRUD, inventory adjustments, batch expiry, and negative stock prevention."""

from datetime import timedelta

from app.utils.datetime_utils import utc_now


def test_product_crud_and_search(client, manager_auth, staff_auth):
    _, manager_headers = manager_auth
    _, staff_headers = staff_auth

    cat = client.post("/api/v1/categories", json={"name": "Dairy"}, headers=manager_headers)
    assert cat.status_code == 201
    cat_id = cat.json()["id"]

    # Create product
    prod = client.post(
        "/api/v1/products",
        json={
            "name": "Greek Yogurt",
            "sku": "DAI-101",
            "category_id": cat_id,
            "unit": "cup",
            "original_price": "50.00",
            "min_selling_price": "25.00",
            "max_discount_percent": "50.00",
        },
        headers=manager_headers,
    )
    assert prod.status_code == 201
    pid = prod.json()["id"]

    # Duplicate SKU blocked
    dup = client.post(
        "/api/v1/products",
        json={
            "name": "Greek Yogurt Copy",
            "sku": "dai-101",
            "category_id": cat_id,
            "original_price": "50.00",
            "min_selling_price": "25.00",
        },
        headers=manager_headers,
    )
    assert dup.status_code == 409

    # Search & filter
    listed = client.get(
        f"/api/v1/products?search=Yogurt&category_id={cat_id}",
        headers=staff_headers,
    )
    assert listed.status_code == 200
    assert listed.json()["total"] == 1

    # Update & deactivate
    upd = client.patch(
        f"/api/v1/products/{pid}",
        json={"original_price": "55.00"},
        headers=manager_headers,
    )
    assert upd.status_code == 200
    assert upd.json()["original_price"] == "55.00"

    assert client.delete(f"/api/v1/products/{pid}", headers=manager_headers).status_code == 204
    active_list = client.get("/api/v1/products", headers=staff_headers)
    assert active_list.json()["total"] == 0


def test_inventory_adjustment_prevents_negative_stock(client, sample_product_and_batch, staff_auth):
    product, batch = sample_product_and_batch
    _, staff_headers = staff_auth

    # Valid adjustment (-2)
    adj = client.post(
        "/api/v1/inventory/adjust",
        json={
            "product_id": product["id"],
            "batch_id": batch["id"],
            "movement_type": "ADJUSTMENT",
            "quantity_delta": "-2.000",
            "notes": "Damaged package removed",
        },
        headers=staff_headers,
    )
    assert adj.status_code == 201
    assert adj.json()["balance_after"] == "18.000"

    # Negative stock must be rejected
    bad_adj = client.post(
        "/api/v1/inventory/adjust",
        json={
            "product_id": product["id"],
            "batch_id": batch["id"],
            "movement_type": "ADJUSTMENT",
            "quantity_delta": "-50.000",
            "notes": "Invalid deduction",
        },
        headers=staff_headers,
    )
    assert bad_adj.status_code == 409


def test_batch_cutoff_and_expiry_scan(client, sample_product_and_batch, manager_auth, staff_auth):
    product, _ = sample_product_and_batch
    _, manager_headers = manager_auth
    _, staff_headers = staff_auth
    now = utc_now()

    # Invalid: cutoff > expiry
    invalid = client.post(
        "/api/v1/batches",
        json={
            "batch_code": "BAD-CUTOFF",
            "product_id": product["id"],
            "initial_quantity": "5",
            "expires_at": (now + timedelta(hours=2)).isoformat(),
            "safe_selling_cutoff_at": (now + timedelta(hours=4)).isoformat(),
        },
        headers=staff_headers,
    )
    assert invalid.status_code == 422

    # Create already-expired batch
    expired_batch = client.post(
        "/api/v1/batches",
        json={
            "batch_code": "EXP-001",
            "product_id": product["id"],
            "initial_quantity": "4",
            "expires_at": (now - timedelta(hours=1)).isoformat(),
            "safe_selling_cutoff_at": (now - timedelta(hours=2)).isoformat(),
        },
        headers=staff_headers,
    )
    assert expired_batch.status_code == 201
    assert expired_batch.json()["status"] == "EXPIRED"

    scan = client.post("/api/v1/batches/run-expiry-scan", headers=manager_headers)
    assert scan.status_code == 200
    expired_list = client.get("/api/v1/batches/expired", headers=staff_headers)
    assert any(b["batch_code"] == "EXP-001" for b in expired_list.json())
