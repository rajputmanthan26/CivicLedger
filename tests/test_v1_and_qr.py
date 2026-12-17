import io
from conftest import login_token

VALID_PNG = (
    b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01"
    b"\x08\x02\x00\x00\x00\x90wS\xde\x00\x00\x00\x0cIDATx\x9cc```\x00\x00"
    b"\x00\x04\x00\x01\xf6\x178U\x00\x00\x00\x00IEND\xaeB`\x82"
)


def test_v1_auth_logout_revokes_token_and_forgot_password(client):
    login_res = client.post(
        "/api/v1/auth/login",
        json={"email": "aarav.sharma@civicledger.edu", "password": "Citizen@1234"},
    )
    assert login_res.status_code == 200
    tok = login_res.get_json()["access_token"]
    hdr = {"Authorization": f"Bearer {tok}"}

    me_res = client.get("/api/v1/auth/me", headers=hdr)
    assert me_res.status_code == 200
    assert me_res.get_json()["user"]["citizen_profile"] is not None

    # Logout must revoke this access token in DB blocklist
    out_res = client.post("/api/v1/auth/logout", headers=hdr)
    assert out_res.status_code == 200
    assert client.get("/api/v1/auth/me", headers=hdr).status_code == 401

    fp_res = client.post("/api/v1/auth/forgot-password", json={"email": "aarav.sharma@civicledger.edu"})
    assert fp_res.status_code == 200
    assert fp_res.get_json()["smtp_configured"] is False


def test_v1_public_qr_verify_zero_pii_and_readonly(client):
    res = client.get("/api/v1/public/verify/CLG-2026-100101")
    assert res.status_code == 200
    data = res.get_json()
    assert data["read_only"] is True
    assert data["complaint_reference"] == "CLG-2026-100101"
    assert data["integrity_status"] == "VERIFIED_AUTHENTIC"
    # Strictly zero citizen PII on public QR verification
    serialized = str(data).lower()
    assert "aarav" not in serialized
    assert "98200" not in serialized
    assert "@civicledger.edu" not in serialized

    # QR SVG renders valid SVG markup
    svg_res = client.get("/api/v1/public/qr/CLG-2026-100101.svg")
    assert svg_res.status_code == 200
    assert b"<svg" in svg_res.data

    # Public track works read-only
    trk_res = client.get("/api/v1/public/track/CLG-2026-100101")
    assert trk_res.status_code == 200
    assert trk_res.get_json()["read_only"] is True


def test_v1_citizen_officer_admin_maps_notifications_and_analytics_pdf(client):
    cit_tok = login_token(client, "aarav.sharma@civicledger.edu", "Citizen@1234")
    off_tok = login_token(client, "officer.water@civicledger.edu", "Officer@1234")
    adm_tok = login_token(client, "admin@civicledger.edu", "Admin@1234")
    cit_h = {"Authorization": f"Bearer {cit_tok}"}
    off_h = {"Authorization": f"Bearer {off_tok}"}
    adm_h = {"Authorization": f"Bearer {adm_tok}"}

    # Citizen cannot call /api/v1/admin/* or /api/v1/officer/*
    assert client.get("/api/v1/admin/dashboard", headers=cit_h).status_code == 403
    assert client.get("/api/v1/admin/analytics", headers=cit_h).status_code == 403
    assert client.get("/api/v1/officer/dashboard", headers=cit_h).status_code == 403

    # Citizen dashboard & profile PUT
    cdash = client.get("/api/v1/citizen/dashboard", headers=cit_h)
    assert cdash.status_code == 200
    assert cdash.get_json()["kpis"]["total_complaints"] >= 1
    assert client.put("/api/v1/citizen/profile", headers=cit_h, json={"city": "Vasai-Virar"}).status_code == 200

    # Officer dashboard & evidence upload
    odash = client.get("/api/v1/officer/dashboard", headers=off_h)
    assert odash.status_code == 200
    ev_up = client.post(
        "/api/v1/officer/complaints/1/evidence",
        headers=off_h,
        data={"evidence_type": "after", "evidence": (io.BytesIO(VALID_PNG), "fixed.png")},
        content_type="multipart/form-data",
    )
    assert ev_up.status_code == 201

    # Maps & Blockchain v1 endpoints
    assert client.get("/api/v1/maps/complaints").status_code == 200
    assert client.get("/api/v1/maps/heatmap").status_code == 200
    assert client.get("/api/v1/blockchain/network").status_code == 200
    hist_res = client.get("/api/v1/blockchain/history/CLG-2026-100101")
    assert hist_res.status_code == 200
    tx_hash = hist_res.get_json()["transactions"][0]["tx_hash"]
    assert client.get(f"/api/v1/blockchain/transaction/{tx_hash}").status_code == 200

    # Notifications v1 PUT read-all
    assert client.get("/api/v1/notifications", headers=cit_h).status_code == 200
    assert client.put("/api/v1/notifications/read-all", headers=cit_h).status_code == 200

    # Admin filtered analytics (empty future range distinguishes empty dataset cleanly) + PDF export
    empty_an = client.get("/api/v1/admin/analytics?start_date=2099-01-01", headers=adm_h)
    assert empty_an.status_code == 200
    assert empty_an.get_json()["has_data"] is False
    assert empty_an.get_json()["kpis"]["total_complaints"] == 0

    full_an = client.get("/api/v1/admin/analytics", headers=adm_h)
    assert full_an.status_code == 200
    an_data = full_an.get_json()
    assert an_data["has_data"] is True
    assert "officer_performance" in an_data
    assert "weekly_trends" in an_data
    assert "monthly_trends" in an_data

    pdf_res = client.get("/api/v1/admin/analytics/report.pdf", headers=adm_h)
    assert pdf_res.status_code == 200
    assert pdf_res.data.startswith(b"%PDF-")

    # Admin dedicated /api/v1/admin/officers creation
    off_create = client.post(
        "/api/v1/admin/officers",
        headers=adm_h,
        json={
            "full_name": "Rameshwar Kale (V1 Officer)",
            "email": "officer.v1@civicledger.edu",
            "password": "Officer@1234",
            "role": "citizen",  # server must force role='officer'
            "department_id": 2,
        },
    )
    assert off_create.status_code == 201
    assert off_create.get_json()["user"]["role"] == "officer"
    assert off_create.get_json()["user"]["officer_profile"] is not None
