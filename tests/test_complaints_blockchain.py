import io
from conftest import login_token
from app.db import session_scope
from app.models import Complaint

VALID_PNG = (
    b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01"
    b"\x08\x02\x00\x00\x00\x90wS\xde\x00\x00\x00\x0cIDATx\x9cc```\x00\x00"
    b"\x00\x04\x00\x01\xf6\x178U\x00\x00\x00\x00IEND\xaeB`\x82"
)


def test_reject_spoofed_image_upload(client):
    token = login_token(client, "aarav.sharma@civicledger.edu", "Citizen@1234")
    res = client.post(
        "/api/complaints",
        headers={"Authorization": f"Bearer {token}"},
        data={
            "title": "Spoofed file test complaint",
            "description": "Testing server magic byte validation against spoofed PNG file.",
            "location_address": "MG Road, Ward 4",
            "city": "Pune",
            "evidence": (io.BytesIO(b"not actually a png"), "fake.png"),
        },
        content_type="multipart/form-data",
    )
    assert res.status_code == 400
    assert "signature" in res.get_json()["error"].lower()


def test_full_grievance_lifecycle_pdf_feedback_reopen_and_tamper_detection(app, client):
    citizen_token = login_token(client, "aarav.sharma@civicledger.edu", "Citizen@1234")
    officer_token = login_token(client, "officer.waste@civicledger.edu", "Officer@1234")

    # 1. Create complaint with valid PNG evidence -> anchored on Hardhat EVM
    create_res = client.post(
        "/api/complaints",
        headers={"Authorization": f"Bearer {citizen_token}"},
        data={
            "title": "Overflowing garbage dumpster near Central Market",
            "description": "Uncollected rotting garbage pile overflowing outside vegetable market for four days.",
            "location_address": "Central Market Gate 2",
            "ward_number": "Ward-08",
            "city": "Chennai",
            "evidence": (io.BytesIO(VALID_PNG), "garbage_pile.png"),
        },
        content_type="multipart/form-data",
    )
    assert create_res.status_code == 201, create_res.get_json()
    created = create_res.get_json()["complaint"]
    cid = created["id"]
    tracking_code = created["tracking_code"]

    assert created["on_chain_id"] >= 5
    assert created["on_chain_tx_hash"].startswith("0x")
    assert len(created["evidences"]) == 1

    # 2. Download PDF Receipt
    pdf_res = client.get(f"/api/complaints/{cid}/receipt.pdf")
    assert pdf_res.status_code == 200
    assert pdf_res.data.startswith(b"%PDF-")

    # 3. Upvote once succeeds, second upvote returns 409
    up1 = client.post(f"/api/complaints/{cid}/upvote", headers={"Authorization": f"Bearer {citizen_token}"})
    assert up1.status_code == 200
    assert up1.get_json()["upvote_count"] == 1
    up2 = client.post(f"/api/complaints/{cid}/upvote", headers={"Authorization": f"Bearer {citizen_token}"})
    assert up2.status_code == 409

    # 4. Invalid workflow jump (submitted -> closed) must be rejected by backend rules
    bad_jump = client.patch(
        f"/api/complaints/{cid}/status",
        headers={"Authorization": f"Bearer {officer_token}"},
        json={"status": "closed", "remarks": "Skipping workflow illegally"},
    )
    assert bad_jump.status_code == 400

    # 5. Officer accepts assignment -> moves to in_progress
    acc = client.post(
        f"/api/complaints/{cid}/assignment-response",
        headers={"Authorization": f"Bearer {officer_token}"},
        json={"action": "accept", "reason": "Crew dispatched"},
    )
    assert acc.status_code == 200
    assert acc.get_json()["complaint"]["status"] == "in_progress"

    # 6. Officer resolves with Before and After photographs
    upd = client.patch(
        f"/api/complaints/{cid}/status",
        headers={"Authorization": f"Bearer {officer_token}"},
        data={
            "status": "resolved",
            "remarks": "Compactor truck cleared waste and sanitized market corner.",
            "before_evidence": (io.BytesIO(VALID_PNG), "before_site.png"),
            "after_evidence": (io.BytesIO(VALID_PNG), "after_site.png"),
        },
        content_type="multipart/form-data",
    )
    assert upd.status_code == 200, upd.get_json()
    resolved_comp = upd.get_json()["complaint"]
    assert resolved_comp["status"] == "resolved"
    ev_types = {e["evidence_type"] for e in resolved_comp["evidences"]}
    assert {"submission", "before", "after"}.issubset(ev_types)

    # 7. Citizen submits feedback & closes complaint -> then tests Reopen!
    fb = client.post(
        f"/api/complaints/{cid}/feedback",
        headers={"Authorization": f"Bearer {citizen_token}"},
        json={"rating": 5, "comment": "Cleaned properly.", "confirm_close": True},
    )
    assert fb.status_code == 200
    assert fb.get_json()["complaint"]["status"] == "closed"

    reopen = client.post(
        f"/api/complaints/{cid}/reopen",
        headers={"Authorization": f"Bearer {citizen_token}"},
        json={"reason": "Garbage overflow returned next morning."},
    )
    assert reopen.status_code == 200
    reopened_comp = reopen.get_json()["complaint"]
    assert reopened_comp["status"] == "reopened"
    assert len(reopened_comp["history"]) >= 5  # History preserved, never overwritten

    # 8. On-chain verification confirms authenticity
    ver_ok = client.post(f"/api/complaints/{cid}/verify")
    assert ver_ok.status_code == 200
    v_data = ver_ok.get_json()
    assert v_data["db_tampered"] is False
    assert v_data["proof"]["verified"] is True
    assert v_data["proof"]["on_chain_status"] == "reopened"

    # 9. Simulate unauthorized SQL DB tampering -> verify endpoint MUST detect mismatch!
    with app.app_context():
        with session_scope() as session:
            comp = session.query(Complaint).filter(Complaint.tracking_code == tracking_code).first()
            original_title = comp.title
            comp.title = "Tampered title in database"

    ver_tampered = client.post(f"/api/complaints/{cid}/verify")
    assert ver_tampered.status_code == 200
    t_data = ver_tampered.get_json()
    assert t_data["db_tampered"] is True
    assert t_data["proof"]["verified"] is False

    with app.app_context():
        with session_scope() as session:
            comp = session.query(Complaint).filter(Complaint.tracking_code == tracking_code).first()
            comp.title = original_title


def test_location_privacy_masking_for_public_viewers(client):
    citizen_token = login_token(client, "aarav.sharma@civicledger.edu", "Citizen@1234")
    res = client.post(
        "/api/complaints",
        headers={"Authorization": f"Bearer {citizen_token}"},
        data={
            "title": "Private residence gate streetlight hazard",
            "description": "Sparking streetlamp pole directly outside private doorway requiring insulation repair.",
            "location_address": "Flat 4B, Shanti Villa, Exact Lane",
            "ward_number": "Ward-03",
            "city": "Thane",
            "latitude": "19.218331",
            "longitude": "72.978091",
            "share_exact_location": "false",
        },
        content_type="multipart/form-data",
    )
    assert res.status_code == 201, res.get_json()
    cid = res.get_json()["complaint"]["id"]

    # Public unauthenticated fetch must mask exact street address & coordinates
    pub_res = client.get(f"/api/complaints/{cid}")
    assert pub_res.status_code == 200
    pub_comp = pub_res.get_json()["complaint"]
    assert pub_comp["location_masked"] is True
    assert "Shanti Villa" not in pub_comp["location_address"]
    assert pub_comp["latitude"] == round(19.218331, 2)

    # Owner citizen sees exact location
    own_res = client.get(
        f"/api/complaints/{cid}",
        headers={"Authorization": f"Bearer {citizen_token}"},
    )
    assert own_res.status_code == 200
    assert own_res.get_json()["complaint"]["latitude"] == 19.218331


def test_private_complaint_evidence_and_ai_duplicate_isolation(client):
    citizen_token = login_token(client, "aarav.sharma@civicledger.edu", "Citizen@1234")
    officer_token = login_token(client, "officer.water@civicledger.edu", "Officer@1234")

    # Also verify application/x-www-form-urlencoded submission works
    form_res = client.post(
        "/api/complaints",
        headers={"Authorization": f"Bearer {citizen_token}"},
        data={
            "title": "Urlencoded private water pipe test",
            "description": "Testing urlencoded submission works alongside multipart form uploads.",
            "location_address": "Private Alley 11",
            "city": "Pune",
            "is_public": "false",
        },
        content_type="application/x-www-form-urlencoded",
    )
    assert form_res.status_code == 201

    priv_res = client.post(
        "/api/complaints",
        headers={"Authorization": f"Bearer {citizen_token}"},
        data={
            "title": "Confidential leaking reservoir behind private boundary",
            "description": "Private seepage complaint inside closed compound; must stay invisible publicly.",
            "location_address": "Closed Compound Gate 7",
            "city": "Thane",
            "latitude": "19.2211",
            "longitude": "72.9811",
            "is_public": "false",
            "evidence": (io.BytesIO(VALID_PNG), "private_photo.png"),
        },
        content_type="multipart/form-data",
    )
    assert priv_res.status_code == 201
    priv = priv_res.get_json()["complaint"]
    ev_url = priv["evidences"][0]["download_url"]

    # Anon cannot download private evidence, owner/officer can
    assert client.get(ev_url).status_code == 403
    assert client.get(ev_url, headers={"Authorization": f"Bearer {citizen_token}"}).status_code == 200
    assert client.get(ev_url, headers={"Authorization": f"Bearer {officer_token}"}).status_code == 200

    # /api/ai/analyze must NOT expose private complaint in public duplicate_candidates
    dup_res = client.post(
        "/api/ai/analyze",
        json={
            "title": "Confidential leaking reservoir behind private boundary",
            "description": "Private seepage complaint inside closed compound.",
            "location_address": "Closed Compound Gate 7",
            "latitude": 19.2211,
            "longitude": 72.9811,
        },
    )
    assert dup_res.status_code == 200
    dups = dup_res.get_json()["duplicate_candidates"]
    assert all(d["tracking_code"] != priv["tracking_code"] for d in dups)


def test_outbox_failure_prevents_fake_verify_and_retries_cleanly(app, client, monkeypatch):
    citizen_token = login_token(client, "aarav.sharma@civicledger.edu", "Citizen@1234")
    admin_token = login_token(client, "admin@civicledger.edu", "Admin@1234")
    bc = app.extensions["blockchain_service"]
    orig_register = bc.register_complaint

    def _boom(*args, **kwargs):
        raise RuntimeError("Simulated RPC node downtime")

    monkeypatch.setattr(bc, "register_complaint", _boom)

    create_res = client.post(
        "/api/complaints",
        headers={"Authorization": f"Bearer {citizen_token}"},
        data={
            "title": "Outbox retry drainage blockage test",
            "description": "Stormwater inlet choked near bus bay; testing reliable outbox queueing when RPC fails.",
            "location_address": "Bus Bay Sector 2",
            "ward_number": "Ward-05",
            "city": "Pune",
        },
        content_type="multipart/form-data",
    )
    assert create_res.status_code == 201
    comp = create_res.get_json()["complaint"]
    assert comp["blockchain_status"] == "FAILED"
    assert comp["on_chain_id"] is None

    # Verify MUST reject unconfirmed records instead of faking success
    verify_fail = client.post(f"/api/complaints/{comp['id']}/verify")
    assert verify_fail.status_code == 400
    assert verify_fail.get_json()["blockchain_status"] == "FAILED"
    bc_verify_fail = client.get(f"/api/blockchain/verify/{comp['tracking_code']}")
    assert bc_verify_fail.status_code == 400
    assert bc_verify_fail.get_json()["verified"] is False

    # Restore RPC and retry via authorized outbox endpoint
    monkeypatch.setattr(bc, "register_complaint", orig_register)
    outbox_res = client.get("/api/blockchain/outbox", headers={"Authorization": f"Bearer {admin_token}"})
    assert outbox_res.status_code == 200
    failed_items = [o for o in outbox_res.get_json()["outbox"] if o["complaint_id"] == comp["id"]]
    assert len(failed_items) == 1

    retry_res = client.post(
        f"/api/blockchain/outbox/{failed_items[0]['id']}/retry",
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert retry_res.status_code == 200
    assert retry_res.get_json()["status"] == "CONFIRMED"

    verify_ok = client.post(f"/api/complaints/{comp['id']}/verify")
    assert verify_ok.status_code == 200
    assert verify_ok.get_json()["proof"]["verified"] is True


def test_geo_search_validation_and_cache(client, monkeypatch):
    bad = client.get("/api/geo/search?q=Vi")
    assert bad.status_code == 400

    class _MockResp:
        def raise_for_status(self):
            return None

        def json(self):
            return [{"display_name": "Virar West, Maharashtra, India", "lat": "19.4559", "lon": "72.8114"}]

    monkeypatch.setattr("app.routes.geo.requests.get", lambda *a, **k: _MockResp())
    r1 = client.get("/api/geo/search?q=Virar%20West%20Station")
    assert r1.status_code == 200
    assert r1.get_json()["results"][0]["latitude"] == 19.4559


def test_offline_evm_full_workflow_assign_officer_resolve_close_and_retry_all(app, client, monkeypatch):
    citizen_token = login_token(client, "aarav.sharma@civicledger.edu", "Citizen@1234")
    officer_token = login_token(client, "officer.water@civicledger.edu", "Officer@1234")
    admin_token = login_token(client, "admin@civicledger.edu", "Admin@1234")

    bc = app.extensions["blockchain_service"]
    orig_register = bc.register_complaint
    orig_update = bc.update_status
    orig_upvote = bc.upvote_complaint

    def _down(*_args, **_kwargs):
        from app.services.blockchain_service import BlockchainUnavailableError

        raise BlockchainUnavailableError("Simulated offline EVM node")

    monkeypatch.setattr(bc, "register_complaint", _down)
    monkeypatch.setattr(bc, "update_status", _down)
    monkeypatch.setattr(bc, "upvote_complaint", _down)

    # 1. Citizen submits while EVM is offline -> saved + outbox queued
    c_res = client.post(
        "/api/complaints",
        headers={"Authorization": f"Bearer {citizen_token}"},
        data={
            "title": "Offline cloud resilience water leak",
            "description": "Testing full assign, accept, resolve, close, and upvote while blockchain RPC is down.",
            "category": "Water Supply",
            "location_address": "Station Road Ward 12",
            "ward_number": "Ward-12",
            "city": "Vasai-Virar",
        },
        content_type="multipart/form-data",
    )
    assert c_res.status_code == 201
    comp = c_res.get_json()["complaint"]
    cid = comp["id"]
    assert comp["blockchain_status"] == "FAILED"

    # 2. Upvote works cleanly and queues in outbox
    up = client.post(f"/api/complaints/{cid}/upvote", headers={"Authorization": f"Bearer {citizen_token}"})
    assert up.status_code == 200
    assert up.get_json()["upvote_count"] == 1

    # 3. Admin assigns to water officer without 503
    me_off = client.get("/api/auth/me", headers={"Authorization": f"Bearer {officer_token}"}).get_json()["user"]
    assign_res = client.post(
        f"/api/admin/complaints/{cid}/assign",
        headers={"Authorization": f"Bearer {admin_token}"},
        json={"department_id": comp["department_id"], "officer_id": me_off["id"], "remarks": "Dispatch field team"},
    )
    assert assign_res.status_code == 200
    assert assign_res.get_json()["complaint"]["status"] == "assigned"

    # 4. Officer accepts and resolves without 503
    acc_res = client.post(
        f"/api/complaints/{cid}/assignment-response",
        headers={"Authorization": f"Bearer {officer_token}"},
        json={"action": "accept", "reason": "On site"},
    )
    assert acc_res.status_code == 200
    assert acc_res.get_json()["complaint"]["status"] == "in_progress"

    res_upd = client.patch(
        f"/api/complaints/{cid}/status",
        headers={"Authorization": f"Bearer {officer_token}"},
        data={"status": "resolved", "remarks": "Pipeline repaired"},
        content_type="multipart/form-data",
    )
    assert res_upd.status_code == 200
    assert res_upd.get_json()["complaint"]["status"] == "resolved"

    # 5. Citizen confirms closure
    fb = client.post(
        f"/api/complaints/{cid}/feedback",
        headers={"Authorization": f"Bearer {citizen_token}"},
        json={"rating": 5, "comment": "Fixed quickly", "confirm_close": True},
    )
    assert fb.status_code == 200
    assert fb.get_json()["complaint"]["status"] == "closed"

    # 6. Restore EVM RPC and run admin retry-all -> confirms register + upvote + all status transitions
    monkeypatch.setattr(bc, "register_complaint", orig_register)
    monkeypatch.setattr(bc, "update_status", orig_update)
    monkeypatch.setattr(bc, "upvote_complaint", orig_upvote)

    retry_all = client.post("/api/blockchain/outbox/retry-all", headers={"Authorization": f"Bearer {admin_token}"})
    assert retry_all.status_code == 200
    results = retry_all.get_json()["results"]
    assert len(results) >= 6
    assert all(r["status"] == "CONFIRMED" for r in results)

    verify_ok = client.post(f"/api/complaints/{cid}/verify")
    assert verify_ok.status_code == 200
    assert verify_ok.get_json()["proof"]["verified"] is True
    r2 = client.get("/api/geo/search?q=Virar%20West%20Station")
    assert r2.status_code == 200
    assert r2.get_json()["cached"] is True
