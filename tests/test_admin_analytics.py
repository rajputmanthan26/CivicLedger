from conftest import login_token


def test_analytics_swagger_and_integrations(client):
    an_res = client.get("/api/analytics/overview")
    assert an_res.status_code == 200
    an_data = an_res.get_json()
    kpis = an_data["kpis"]
    assert kpis["total_complaints"] >= 4
    assert kpis["blockchain_transactions"] >= 7
    assert len(an_data["repeated_areas"]) >= 1
    assert len(an_data["most_reported_issues"]) >= 1

    int_res = client.get("/api/system/integrations")
    assert int_res.status_code == 200
    ids = {i["id"] for i in int_res.get_json()["integrations"]}
    assert ids == {"database", "blockchain", "ai_provider", "ipfs", "smtp"}

    swagger_res = client.get("/api/openapi.json")
    assert swagger_res.status_code == 200
    spec = swagger_res.get_json()
    assert spec["openapi"] == "3.0.3"
    assert "swagger" not in spec

    docs_res = client.get("/api/docs/")
    assert docs_res.status_code == 200
    assert b"swagger-ui" in docs_res.data.lower()


def test_admin_user_category_assignment_settings_and_sla_sweep(client):
    admin_token = login_token(client, "admin@civicledger.edu", "Admin@1234")
    headers = {"Authorization": f"Bearer {admin_token}"}

    # Create category
    cat_res = client.post(
        "/api/admin/categories",
        headers=headers,
        json={"name": "Coastal Erosion & Bunds", "default_sla_hours": 48},
    )
    assert cat_res.status_code == 201

    # Create officer
    usr_res = client.post(
        "/api/admin/users",
        headers=headers,
        json={
            "full_name": "Neha Kulkarni (New Officer)",
            "email": "officer.drain@civicledger.edu",
            "password": "Officer@1234",
            "role": "officer",
            "department_id": 5,
        },
    )
    assert usr_res.status_code == 201
    new_officer_id = usr_res.get_json()["user"]["id"]

    # Assign complaint #4
    assign_res = client.post(
        "/api/admin/complaints/4/assign",
        headers=headers,
        json={"department_id": 5, "officer_id": new_officer_id, "remarks": "Assigned for urgent desilting"},
    )
    assert assign_res.status_code == 200
    assert assign_res.get_json()["complaint"]["status"] == "assigned"

    # Update platform settings
    set_res = client.patch(
        "/api/admin/settings",
        headers=headers,
        json={"settings": {"default_sla_hours": "36"}},
    )
    assert set_res.status_code == 200

    # Run SLA sweep
    sweep_res = client.post("/api/admin/sla-sweep", headers=headers)
    assert sweep_res.status_code == 200
    assert sweep_res.get_json()["escalated_count"] >= 1

    # Immediate repeat sweep must be idempotent (0 duplicate L1 escalations)
    esc_before = len(client.get("/api/admin/escalations", headers=headers).get_json()["escalations"])
    sweep_again = client.post("/api/admin/sla-sweep", headers=headers)
    assert sweep_again.status_code == 200
    assert sweep_again.get_json()["escalated_count"] == 0
    esc_after = len(client.get("/api/admin/escalations", headers=headers).get_json()["escalations"])
    assert esc_after == esc_before

    logs_res = client.get("/api/admin/audit-logs", headers=headers)
    assert logs_res.status_code == 200
    actions = [l["action"] for l in logs_res.get_json()["audit_logs"]]
    assert "SLA_SWEEP_EXECUTED" in actions
    assert "COMPLAINT_ASSIGNED_BY_ADMIN" in actions
