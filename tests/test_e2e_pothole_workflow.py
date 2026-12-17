import io
import pytest
from sqlalchemy.exc import IntegrityError
from conftest import login_token
from app.db import session_scope
from app.models import Complaint, ComplaintUpvote, CitizenProfile, User

VALID_PNG = (
    b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01"
    b"\x08\x02\x00\x00\x00\x90wS\xde\x00\x00\x00\x0cIDATx\x9cc```\x00\x00"
    b"\x00\x04\x00\x01\xf6\x178U\x00\x00\x00\x00IEND\xaeB`\x82"
)


def test_complete_e2e_pothole_scenario_and_controlled_tamper_detection(app, client):
    # 1. Citizen registers & logs in
    reg_email = "e2e.citizen@civicledger.edu"
    reg_res = client.post(
        "/api/v1/auth/register",
        json={
            "full_name": "E2E Citizen Tester",
            "email": reg_email,
            "password": "E2eUser@1234",
            "city": "Pune",
            "ward_number": "Ward-05",
        },
    )
    assert reg_res.status_code == 201, reg_res.get_json()

    login_res = client.post(
        "/api/v1/auth/login",
        json={"email": reg_email, "password": "E2eUser@1234"},
    )
    assert login_res.status_code == 200
    cit_tok = login_res.get_json()["access_token"]
    cit_hdr = {"Authorization": f"Bearer {cit_tok}"}

    # Snapshot initial admin analytics before E2E complaint
    adm_tok = login_token(client, "admin@civicledger.edu", "Admin@1234")
    adm_hdr = {"Authorization": f"Bearer {adm_tok}"}
    an_before = client.get("/api/v1/admin/analytics", headers=adm_hdr).get_json()

    # 2. Citizen submits a pothole complaint -> stored in DB & confirmed on blockchain
    sub_res = client.post(
        "/api/v1/citizen/complaints",
        headers=cit_hdr,
        data={
            "title": "Severe deep pothole near Shivajinagar Bus Depot",
            "description": "Large deep asphalt pothole filled with water posing motorcycle accident hazard.",
            "category": "Roads and Potholes",
            "location_address": "Shivajinagar Depot Junction",
            "ward_number": "Ward-05",
            "city": "Pune",
            "latitude": "18.5308",
            "longitude": "73.8475",
            "evidence": (io.BytesIO(VALID_PNG), "pothole_before.png"),
        },
        content_type="multipart/form-data",
    )
    assert sub_res.status_code == 201, sub_res.get_json()
    comp = sub_res.get_json()["complaint"]
    cid = comp["id"]
    code = comp["tracking_code"]
    assert comp["blockchain_status"] == "CONFIRMED"
    assert comp["on_chain_id"] is not None
    assert comp["on_chain_tx_hash"].startswith("0x")

    # 3. Officer logs in, sees assignment, accepts, uploads resolution evidence & marks resolved
    off_tok = login_token(client, "officer.roads@civicledger.edu", "Officer@1234")
    off_hdr = {"Authorization": f"Bearer {off_tok}"}
    off_list = client.get("/api/v1/officer/complaints", headers=off_hdr).get_json()["complaints"]
    assert any(c["id"] == cid for c in off_list)

    acc_res = client.post(
        f"/api/v1/officer/complaints/{cid}/accept",
        headers=off_hdr,
        json={"reason": "Patchwork crew dispatched."},
    )
    assert acc_res.status_code == 200
    assert acc_res.get_json()["complaint"]["status"] == "in_progress"

    ev_res = client.post(
        f"/api/v1/officer/complaints/{cid}/evidence",
        headers=off_hdr,
        data={"evidence_type": "after", "evidence": (io.BytesIO(VALID_PNG), "pothole_repaired.png")},
        content_type="multipart/form-data",
    )
    assert ev_res.status_code == 201

    res_upd = client.put(
        f"/api/v1/officer/complaints/{cid}/status",
        headers=off_hdr,
        json={"status": "resolved", "remarks": "Pothole compacted and resurfaced cleanly."},
    )
    assert res_upd.status_code == 200
    assert res_upd.get_json()["complaint"]["status"] == "resolved"

    # 4. Citizen views updated status & verifies blockchain history
    cit_view = client.get(f"/api/v1/citizen/complaints/{cid}", headers=cit_hdr)
    assert cit_view.status_code == 200
    assert cit_view.get_json()["complaint"]["status"] == "resolved"
    assert len(cit_view.get_json()["complaint"]["blockchain_transactions"]) >= 3

    hist_res = client.get(f"/api/v1/blockchain/history/{code}")
    assert hist_res.status_code == 200
    assert len(hist_res.get_json()["on_chain_audit_trail"]) >= 3

    # 5. Public QR SVG + Read-only Public QR verification
    assert b"<svg" in client.get(f"/api/v1/public/qr/{code}.svg").data
    qr_ver = client.get(f"/api/v1/public/verify/{code}")
    assert qr_ver.status_code == 200
    assert qr_ver.get_json()["integrity_status"] == "VERIFIED_AUTHENTIC"
    assert "E2E Citizen" not in str(qr_ver.get_json())

    # 6. Admin sees updated live analytics
    an_after = client.get("/api/v1/admin/analytics", headers=adm_hdr).get_json()
    assert an_after["kpis"]["total_complaints"] == an_before["kpis"]["total_complaints"] + 1
    assert an_after["kpis"]["resolved_complaints"] == an_before["kpis"]["resolved_complaints"] + 1

    # 7. Failure Scenario: Controlled DB tamper detection (restored cleanly afterward)
    with app.app_context():
        with session_scope() as session:
            db_comp = session.query(Complaint).filter(Complaint.id == cid).first()
            orig_title = db_comp.title
            db_comp.title = "TAMPERED DESCRIPTION IN DB"

    tamper_qr = client.get(f"/api/v1/public/verify/{code}")
    assert tamper_qr.status_code == 200
    t_json = tamper_qr.get_json()
    assert t_json["verified"] is False
    assert t_json["db_tampered"] is True
    assert t_json["integrity_status"] == "TAMPER_DETECTED"

    with app.app_context():
        with session_scope() as session:
            db_comp = session.query(Complaint).filter(Complaint.id == cid).first()
            db_comp.title = orig_title


def test_database_constraints_foreign_keys_and_unique_guards(app):
    with app.app_context():
        with session_scope() as session:
            user = session.query(User).filter(User.role == "citizen").first()
            comp = session.query(Complaint).first()
            assert user is not None and comp is not None
            profile = session.query(CitizenProfile).filter(CitizenProfile.user_id == user.id).first()
            assert profile is not None

        # Duplicate unique constraint check inside an isolated transaction
        with pytest.raises(IntegrityError):
            with session_scope() as session:
                session.add(
                    ComplaintUpvote(
                        complaint_id=comp.id,
                        user_id=user.id,
                        citizen_hash="0xdup1",
                    )
                )
                session.flush()
                session.add(
                    ComplaintUpvote(
                        complaint_id=comp.id,
                        user_id=user.id,
                        citizen_hash="0xdup2",
                    )
                )
                session.flush()
