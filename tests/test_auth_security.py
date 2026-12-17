from conftest import login_token


def test_security_headers_present(client):
    res = client.get("/api/health")
    assert res.status_code == 200
    assert res.headers.get("X-Content-Type-Options") == "nosniff"
    assert res.headers.get("X-Frame-Options") == "DENY"


def test_register_profile_update_and_login(client):
    bad_res = client.post(
        "/api/auth/register",
        json={"full_name": "Test User", "email": "weak@example.com", "password": "123"},
    )
    assert bad_res.status_code == 400

    ok_res = client.post(
        "/api/auth/register",
        json={
            "full_name": "Riya Kulkarni",
            "email": "riya.kulkarni@example.com",
            "password": "StrongPass@2026",
            "city": "Pune",
            "ward_number": "Ward-07",
        },
    )
    assert ok_res.status_code == 201
    data = ok_res.get_json()
    assert data["user"]["role"] == "citizen"
    token = data["access_token"]

    # Profile management
    prof_res = client.patch(
        "/api/auth/profile",
        headers={"Authorization": f"Bearer {token}"},
        json={"full_name": "Riya S. Kulkarni", "ward_number": "Ward-09"},
    )
    assert prof_res.status_code == 200
    assert prof_res.get_json()["user"]["ward_number"] == "Ward-09"

    dup_res = client.post(
        "/api/auth/register",
        json={"full_name": "Riya", "email": "riya.kulkarni@example.com", "password": "StrongPass@2026"},
    )
    assert dup_res.status_code == 409

    bad_login = client.post(
        "/api/auth/login",
        json={"email": "riya.kulkarni@example.com", "password": "WrongPassword!"},
    )
    assert bad_login.status_code == 401


def test_rbac_enforcement(client):
    citizen_token = login_token(client, "aarav.sharma@civicledger.edu", "Citizen@1234")
    headers = {"Authorization": f"Bearer {citizen_token}"}

    # Citizen cannot access admin/officer endpoints
    assert client.get("/api/admin/users", headers=headers).status_code == 403
    assert client.post("/api/admin/users", headers=headers, json={}).status_code == 403
    assert client.post("/api/admin/categories", headers=headers, json={}).status_code == 403
    assert client.patch("/api/admin/settings", headers=headers, json={"settings": {}}).status_code == 403
    assert client.post("/api/admin/sla-sweep", headers=headers).status_code == 403
    assert client.post("/api/ai/retrain", headers=headers).status_code == 403
    assert client.post("/api/complaints/1/assignment-response", headers=headers, json={"action": "accept"}).status_code == 403
    assert (
        client.patch(
            "/api/complaints/1/status",
            headers=headers,
            json={"status": "resolved", "remarks": "Unauthorized self-resolve"},
        ).status_code
        == 403
    )
