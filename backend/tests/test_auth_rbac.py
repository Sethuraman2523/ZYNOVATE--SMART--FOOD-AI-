"""Tests for authentication, JWT revocation, and RBAC permissions."""

from app.core.security import decode_access_token


def test_root_endpoint(client):
    resp = client.get("/")
    assert resp.status_code == 200
    assert resp.json()["api_prefix"] == "/api/v1"


def test_register_login_me_and_logout_revocation(client):
    reg = client.post(
        "/api/v1/auth/register",
        json={
            "email": "newstaff@example.com",
            "full_name": "Alex Rivera",
            "password": "SecurePassword123!",
            "role": "STAFF",
        },
    )
    assert reg.status_code == 201
    data = reg.json()
    assert "password" not in data["user"]
    assert "hashed_password" not in data["user"]
    token = data["access_token"]
    headers = {"Authorization": f"Bearer {token}"}

    # Verify /auth/me works
    me = client.get("/api/v1/auth/me", headers=headers)
    assert me.status_code == 200
    assert me.json()["email"] == "newstaff@example.com"

    # Bad password rejected
    bad_login = client.post(
        "/api/v1/auth/login",
        json={"email": "newstaff@example.com", "password": "WrongPassword!"},
    )
    assert bad_login.status_code == 401

    # Valid login works
    login = client.post(
        "/api/v1/auth/login",
        json={"email": "newstaff@example.com", "password": "SecurePassword123!"},
    )
    assert login.status_code == 200

    # Logout invalidates token
    logout = client.post("/api/v1/auth/logout", headers=headers)
    assert logout.status_code == 200

    me_after = client.get("/api/v1/auth/me", headers=headers)
    assert me_after.status_code == 401


def test_rbac_permissions_enforced(client, admin_auth, manager_auth, staff_auth, partner_auth):
    _, admin_headers = admin_auth
    _, staff_headers = staff_auth
    _, partner_headers = partner_auth

    # Only Admin can list all users
    assert client.get("/api/v1/users", headers=admin_headers).status_code == 200
    assert client.get("/api/v1/users", headers=staff_headers).status_code == 403
    assert client.get("/api/v1/users", headers=partner_headers).status_code == 403

    # Donation partner cannot view inventory or create products
    assert client.get("/api/v1/inventory", headers=partner_headers).status_code == 403
    assert client.post("/api/v1/categories", json={"name": "Dairy"}, headers=staff_headers).status_code == 403

    # Missing auth fails with 401
    assert client.get("/api/v1/products").status_code == 401
    assert decode_access_token(admin_headers["Authorization"].split()[1])["role"] == "ADMIN"
