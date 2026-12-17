import io
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path

from flask import Blueprint, Response, current_app, jsonify, request
from flask_jwt_extended import get_jwt, jwt_required, verify_jwt_in_request
from reportlab.graphics import renderSVG
from reportlab.graphics.barcode import qr
from reportlab.graphics.shapes import Drawing
from sqlalchemy import or_

from ..db import session_scope
from ..models import (
    BlockchainOutbox,
    BlockchainTransaction,
    Complaint,
    ComplaintAssignment,
    ComplaintEvidence,
    ComplaintStatusHistory,
    Department,
    EscalationHistory,
    Notification,
    User,
)
from ..security import (
    compute_complaint_keccak_hash,
    compute_text_digest,
    current_user_id,
    record_audit_log,
    role_required,
    sanitize_text,
)
from ..services.outbox_service import retry_outbox_entry
from . import admin as admin_routes
from . import auth as auth_routes
from . import blockchain as blockchain_routes
from . import complaints as complaint_routes
from .analytics import RESOLVED_STATUSES, build_analytics_payload, generate_analytics_pdf

v1_bp = Blueprint("v1", __name__, url_prefix="/api/v1")

CHAIN_NAMES = {
    31337: "Hardhat Local EVM",
    11155111: "Ethereum Sepolia Testnet",
    1: "Ethereum Mainnet",
}


def _explorer_link(chain_id: int | None, tx_hash: str | None) -> str | None:
    if not tx_hash:
        return None
    if chain_id == 11155111:
        base = current_app.config.get("SEPOLIA_EXPLORER_BASE", "https://sepolia.etherscan.io")
        return f"{base}/tx/{tx_hash}"
    return None


def _optional_jwt_claims() -> tuple[int | None, str | None]:
    try:
        verify_jwt_in_request(optional=True)
        claims = get_jwt() or {}
        sub = claims.get("sub")
        return (int(sub) if sub is not None else None, claims.get("role"))
    except Exception:
        return None, None


def _lookup_complaint(session, identifier: str):
    clean = str(identifier or "").strip()
    if clean.isdigit():
        comp = session.query(Complaint).filter(Complaint.id == int(clean)).first()
        if comp:
            return comp
    return session.query(Complaint).filter(Complaint.tracking_code == clean.upper()).first()


# ---------------------------------------------------------------------------
# AUTHENTICATION (/api/v1/auth/...)
# ---------------------------------------------------------------------------
@v1_bp.post("/auth/register")
def v1_register():
    return auth_routes.register()


@v1_bp.post("/auth/login")
def v1_login():
    return auth_routes.login()


@v1_bp.post("/auth/logout")
@jwt_required(verify_type=False)
def v1_logout():
    return auth_routes.logout()


@v1_bp.get("/auth/me")
@jwt_required()
def v1_me():
    return auth_routes.me()


@v1_bp.post("/auth/refresh")
@jwt_required(refresh=True)
def v1_refresh():
    return auth_routes.refresh()


@v1_bp.post("/auth/forgot-password")
def v1_forgot_password():
    return auth_routes.forgot_password()


# ---------------------------------------------------------------------------
# CITIZEN (/api/v1/citizen/...)
# ---------------------------------------------------------------------------
@v1_bp.get("/citizen/dashboard")
@role_required("citizen")
def v1_citizen_dashboard():
    uid = current_user_id()
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    with session_scope() as session:
        user = session.query(User).filter(User.id == uid).first()
        comps = (
            session.query(Complaint)
            .filter(Complaint.citizen_id == uid)
            .order_by(Complaint.created_at.desc())
            .all()
        )
        unread = (
            session.query(Notification)
            .filter(Notification.user_id == uid, Notification.is_read.is_(False))
            .count()
        )
        resolved = sum(1 for c in comps if c.status in RESOLVED_STATUSES)
        reopened = sum(1 for c in comps if c.status == "reopened")
        overdue = sum(
            1
            for c in comps
            if c.status not in RESOLVED_STATUSES + ("rejected",) and c.sla_deadline and c.sla_deadline < now
        )
        return jsonify(
            {
                "profile": user.to_dict() if user else None,
                "kpis": {
                    "total_complaints": len(comps),
                    "resolved_complaints": resolved,
                    "open_complaints": len(comps) - resolved,
                    "reopened_complaints": reopened,
                    "overdue_complaints": overdue,
                    "unread_notifications": unread,
                },
                "recent_complaints": [c.to_dict(viewer_role="citizen", viewer_id=uid) for c in comps[:10]],
            }
        )


@v1_bp.put("/citizen/profile")
@role_required("citizen")
def v1_citizen_profile():
    return auth_routes.update_profile()


@v1_bp.get("/citizen/complaints")
@role_required("citizen")
def v1_citizen_complaints():
    uid = current_user_id()
    page = max(1, request.args.get("page", default=1, type=int))
    per_page = min(50, max(1, request.args.get("per_page", default=20, type=int)))
    status_flt = sanitize_text(request.args.get("status"), 32).lower()
    with session_scope() as session:
        q = session.query(Complaint).filter(Complaint.citizen_id == uid)
        if status_flt:
            q = q.filter(Complaint.status == status_flt)
        total = q.count()
        rows = q.order_by(Complaint.created_at.desc()).offset((page - 1) * per_page).limit(per_page).all()
        return jsonify(
            {
                "complaints": [c.to_dict(viewer_role="citizen", viewer_id=uid) for c in rows],
                "pagination": {"page": page, "per_page": per_page, "total": total},
            }
        )


@v1_bp.post("/citizen/complaints")
@role_required("citizen")
def v1_citizen_create_complaint():
    return complaint_routes.create_complaint()


@v1_bp.get("/citizen/complaints/<identifier>")
@role_required("citizen")
def v1_citizen_get_complaint(identifier: str):
    uid = current_user_id()
    with session_scope() as session:
        comp = _lookup_complaint(session, identifier)
        if not comp:
            return jsonify({"error": "Complaint not found."}), 404
        if comp.citizen_id != uid:
            return jsonify({"error": "Forbidden: complaint belongs to another citizen."}), 403
        return jsonify({"complaint": comp.to_dict(include_details=True, viewer_role="citizen", viewer_id=uid)})


@v1_bp.post("/citizen/complaints/<int:complaint_id>/feedback")
@role_required("citizen")
def v1_citizen_feedback(complaint_id: int):
    return complaint_routes.submit_citizen_feedback(complaint_id)


@v1_bp.post("/citizen/complaints/<int:complaint_id>/reopen")
@role_required("citizen")
def v1_citizen_reopen(complaint_id: int):
    return complaint_routes.reopen_complaint(complaint_id)


# ---------------------------------------------------------------------------
# PUBLIC TRACKING & QR CODE VERIFICATION (/api/v1/public/...) — ZERO PII
# ---------------------------------------------------------------------------
def _public_permitted_snapshot(comp: Complaint) -> dict:
    """Return read-only public status without citizen name, email, phone, or unconsented address."""
    return {
        "tracking_code": comp.tracking_code,
        "title": comp.title,
        "category": comp.category,
        "priority": comp.priority,
        "status": comp.status,
        "department_name": comp.department.name if comp.department else None,
        "city": comp.city,
        "ward_number": comp.ward_number,
        "state": comp.state,
        "sla_hours": comp.sla_hours,
        "sla_deadline": comp.sla_deadline.isoformat() if comp.sla_deadline else None,
        "escalated": comp.escalated,
        "escalation_level": comp.escalation_level,
        "upvote_count": comp.upvote_count,
        "created_at": comp.created_at.isoformat() if comp.created_at else None,
        "resolved_at": comp.resolved_at.isoformat() if comp.resolved_at else None,
        "status_timeline": [
            {
                "status": h.new_status,
                "remarks": h.remarks,
                "on_chain_tx_hash": h.on_chain_tx_hash,
                "block_number": h.block_number,
                "timestamp": h.created_at.isoformat() if h.created_at else None,
            }
            for h in comp.history
        ],
    }


@v1_bp.get("/public/track/<identifier>")
def v1_public_track(identifier: str):
    uid, role = _optional_jwt_claims()

    with session_scope() as session:
        comp = _lookup_complaint(session, identifier)
        if not comp:
            return jsonify({"error": f"Complaint '{identifier}' not found."}), 404
        if not comp.is_public:
            if uid is None or (uid != comp.citizen_id and role not in ("admin", "officer", "auditor")):
                return jsonify({"error": "This complaint is marked private by the citizen."}), 403
        return jsonify({"complaint": _public_permitted_snapshot(comp), "read_only": True})


@v1_bp.get("/public/verify/<identifier>")
def v1_public_verify(identifier: str):
    """Read-only QR & public blockchain integrity endpoint with zero citizen PII."""
    uid, role = _optional_jwt_claims()

    bc_service = current_app.extensions["blockchain_service"]
    with session_scope() as session:
        comp = _lookup_complaint(session, identifier)
        if not comp:
            return jsonify({"error": f"Complaint '{identifier}' not found."}), 404
        if not comp.is_public:
            if uid is None or (uid != comp.citizen_id and role not in ("admin", "officer", "auditor")):
                return jsonify({"error": "Verification unavailable publicly: private complaint."}), 403

        recomputed_hash = compute_complaint_keccak_hash(
            tracking_code=comp.tracking_code,
            title=comp.title,
            description=comp.description,
            category=comp.category,
            city=comp.city,
            ward_number=comp.ward_number or "",
            citizen_id=comp.citizen_id,
            schema_version=comp.hash_schema_version or "clg-hash-v1",
        )

        tx = comp.blockchain_txs[0] if comp.blockchain_txs else None
        chain_id = tx.chain_id if tx else None

        if comp.blockchain_status != "CONFIRMED" or not comp.on_chain_id:
            return jsonify(
                {
                    "read_only": True,
                    "complaint_reference": comp.tracking_code,
                    "public_status": _public_permitted_snapshot(comp),
                    "integrity_status": "PENDING_BLOCKCHAIN",
                    "verified": False,
                    "hash_schema_version": comp.hash_schema_version,
                    "stored_hash": comp.complaint_hash,
                    "recomputed_hash": recomputed_hash,
                    "blockchain": {
                        "status": comp.blockchain_status,
                        "on_chain_id": comp.on_chain_id,
                        "tx_hash": comp.on_chain_tx_hash,
                        "error": comp.blockchain_error,
                    },
                }
            )

        try:
            proof = bc_service.verify_complaint(comp.on_chain_id, recomputed_hash)
            chain_id = proof.get("chain_id") or chain_id
            db_tampered = recomputed_hash != proof.get("on_chain_hash")
            verified = bool(proof.get("verified") and not db_tampered)
            integrity_status = "VERIFIED_AUTHENTIC" if verified else "TAMPER_DETECTED"
        except Exception as exc:
            proof = {"verified": False, "error": str(exc)}
            db_tampered = recomputed_hash != comp.complaint_hash
            verified = False
            integrity_status = "BLOCKCHAIN_UNREACHABLE"

        return jsonify(
            {
                "read_only": True,
                "complaint_reference": comp.tracking_code,
                "public_status": _public_permitted_snapshot(comp),
                "integrity_status": integrity_status,
                "verified": verified,
                "db_tampered": db_tampered,
                "hash_schema_version": comp.hash_schema_version,
                "stored_hash": comp.complaint_hash,
                "recomputed_hash": recomputed_hash,
                "blockchain": {
                    "status": comp.blockchain_status,
                    "on_chain_id": comp.on_chain_id,
                    "tx_hash": comp.on_chain_tx_hash,
                    "block_number": tx.block_number if tx else None,
                    "gas_used": tx.gas_used if tx else None,
                    "network_name": CHAIN_NAMES.get(chain_id, f"EVM #{chain_id}" if chain_id else "Unknown"),
                    "explorer_url": _explorer_link(chain_id, comp.on_chain_tx_hash),
                    "on_chain_hash": proof.get("on_chain_hash"),
                    "on_chain_status": proof.get("on_chain_status"),
                    "audit_trail": proof.get("audit_trail", []),
                },
            }
        )


@v1_bp.get("/public/qr/<tracking_code>.svg")
def v1_public_qr_svg(tracking_code: str):
    """Render an offline SVG QR code pointing strictly to the read-only public verification route."""
    uid, role = _optional_jwt_claims()

    with session_scope() as session:
        comp = _lookup_complaint(session, tracking_code)
        if not comp:
            return jsonify({"error": "Complaint not found."}), 404
        if not comp.is_public:
            if uid is None or (uid != comp.citizen_id and role not in ("admin", "officer", "auditor")):
                return jsonify({"error": "Forbidden: private complaint."}), 403
        code = comp.tracking_code

    frontend_base = (current_app.config.get("FRONTEND_BASE_URL") or "").strip().rstrip("/")
    base_url = frontend_base or request.host_url.rstrip("/")
    target_url = f"{base_url}/public/verify/{code}"
    qr_widget = qr.QrCodeWidget(target_url)
    bounds = qr_widget.getBounds()
    w = bounds[2] - bounds[0]
    h = bounds[3] - bounds[1]
    size = 180
    drawing = Drawing(size, size, transform=[size / w, 0, 0, size / h, 0, 0])
    drawing.add(qr_widget)
    svg_str = renderSVG.drawToString(drawing)
    return Response(svg_str, mimetype="image/svg+xml", headers={"Cache-Control": "public, max-age=3600"})


# ---------------------------------------------------------------------------
# OFFICER (/api/v1/officer/...)
# ---------------------------------------------------------------------------
@v1_bp.get("/officer/dashboard")
@role_required("officer", "admin")
def v1_officer_dashboard():
    uid = current_user_id()
    role = get_jwt().get("role")
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    with session_scope() as session:
        user = session.query(User).filter(User.id == uid).first()
        q = session.query(Complaint)
        if role == "officer" and user and user.department_id:
            q = q.filter(or_(Complaint.assigned_officer_id == uid, Complaint.department_id == user.department_id))
        comps = q.order_by(Complaint.created_at.desc()).all()
        resolved = sum(1 for c in comps if c.status in RESOLVED_STATUSES)
        overdue = sum(
            1
            for c in comps
            if c.status not in RESOLVED_STATUSES + ("rejected",) and c.sla_deadline and c.sla_deadline < now
        )
        pending_accept = sum(1 for c in comps if c.assigned_officer_id == uid and c.assignment_status == "pending")
        return jsonify(
            {
                "officer": user.to_dict() if user else None,
                "kpis": {
                    "department_total": len(comps),
                    "assigned_to_me": sum(1 for c in comps if c.assigned_officer_id == uid),
                    "pending_acceptance": pending_accept,
                    "resolved": resolved,
                    "overdue": overdue,
                },
                "complaints": [c.to_dict(viewer_role=role, viewer_id=uid) for c in comps[:25]],
            }
        )


@v1_bp.get("/officer/complaints")
@role_required("officer", "admin")
def v1_officer_complaints():
    uid = current_user_id()
    role = get_jwt().get("role")
    page = max(1, request.args.get("page", default=1, type=int))
    per_page = min(50, max(1, request.args.get("per_page", default=20, type=int)))
    with session_scope() as session:
        user = session.query(User).filter(User.id == uid).first()
        q = session.query(Complaint)
        if role == "officer" and user and user.department_id:
            q = q.filter(or_(Complaint.assigned_officer_id == uid, Complaint.department_id == user.department_id))
        total = q.count()
        rows = q.order_by(Complaint.created_at.desc()).offset((page - 1) * per_page).limit(per_page).all()
        return jsonify(
            {
                "complaints": [c.to_dict(viewer_role=role, viewer_id=uid) for c in rows],
                "pagination": {"page": page, "per_page": per_page, "total": total},
            }
        )


@v1_bp.post("/officer/complaints/<int:complaint_id>/accept")
@role_required("officer", "admin")
def v1_officer_accept(complaint_id: int):
    # Inject accept payload via request.cached_json? Cleanest shared delegation:
    return _officer_assignment_helper(complaint_id, "accept")


@v1_bp.post("/officer/complaints/<int:complaint_id>/reject")
@role_required("officer", "admin")
def v1_officer_reject(complaint_id: int):
    return _officer_assignment_helper(complaint_id, "reject")


def _officer_assignment_helper(complaint_id: int, action: str):
    uid = current_user_id()
    role = get_jwt().get("role")
    raw = request.get_json(silent=True) or {}
    reason = sanitize_text(raw.get("reason"), 255) or ("Accepted for resolution." if action == "accept" else "Rejected for reassignment.")
    bc_service = current_app.extensions["blockchain_service"]

    with session_scope() as session:
        comp = session.query(Complaint).filter(Complaint.id == complaint_id).first()
        if not comp:
            return jsonify({"error": "Complaint not found."}), 404
        actor = session.query(User).filter(User.id == uid).first()
        if role == "officer" and comp.assigned_officer_id not in (None, uid):
            return jsonify({"error": "Forbidden: complaint is assigned to another officer."}), 403

        if action == "accept":
            comp.assignment_status = "accepted"
            comp.assignment_reason = reason
            if comp.assigned_officer_id is None:
                comp.assigned_officer_id = uid
            target_st = "in_progress"
        else:
            comp.assignment_status = "rejected"
            comp.assignment_reason = reason
            comp.assigned_officer_id = None
            target_st = "under_review"

        session.add(
            ComplaintAssignment(
                complaint_id=comp.id,
                department_id=comp.department_id,
                officer_id=uid,
                status="accepted" if action == "accept" else "rejected",
                remarks=reason,
                responded_at=datetime.now(timezone.utc).replace(tzinfo=None),
            )
        )
        digest = compute_text_digest(f"Assignment {action}: {reason}")
        tx_hash, block_num = None, None
        if comp.on_chain_id and comp.blockchain_status == "CONFIRMED":
            try:
                receipt = bc_service.update_status(comp.on_chain_id, target_st, digest, "")
                tx_hash = receipt["tx_hash"]
                block_num = receipt["block_number"]
                session.add(
                    BlockchainTransaction(
                        complaint_id=comp.id,
                        tx_type=f"ASSIGNMENT_{action.upper()}ED",
                        tx_hash=tx_hash,
                        block_number=block_num,
                        gas_used=receipt["gas_used"],
                        contract_address=receipt["contract_address"],
                        chain_id=receipt["chain_id"],
                        status="confirmed",
                        payload_hash=digest,
                    )
                )
            except Exception:
                pass
        old_st = comp.status
        comp.status = target_st
        session.add(
            ComplaintStatusHistory(
                complaint_id=comp.id,
                actor_id=uid,
                old_status=old_st,
                new_status=target_st,
                remarks=f"{actor.full_name if actor else 'Officer'} ({action}): {reason}",
                remark_digest=digest,
                on_chain_tx_hash=tx_hash,
                block_number=block_num,
            )
        )
        record_audit_log(
            session, actor_id=uid, actor_role=role, action=f"ASSIGNMENT_{action.upper()}ED",
            resource_type="complaint", resource_id=comp.tracking_code, details={"reason": reason},
        )
        session.flush()
        session.refresh(comp)
        return jsonify({"complaint": comp.to_dict(include_details=True, viewer_role=role, viewer_id=uid)})


@v1_bp.put("/officer/complaints/<int:complaint_id>/status")
@role_required("officer", "admin")
def v1_officer_update_status(complaint_id: int):
    return complaint_routes.update_complaint_status(complaint_id)


@v1_bp.post("/officer/complaints/<int:complaint_id>/evidence")
@role_required("officer", "admin")
def v1_officer_upload_evidence(complaint_id: int):
    uid = current_user_id()
    role = get_jwt().get("role")
    ev_type = sanitize_text(request.form.get("evidence_type"), 24) or "resolution"
    if ev_type not in ("submission", "before", "after", "resolution"):
        ev_type = "resolution"
    files = request.files.getlist("evidence")
    if not files or not any(f.filename for f in files):
        return jsonify({"error": "Upload at least one image or PDF file under field 'evidence'."}), 400

    ipfs_service = current_app.extensions["ipfs_service"]
    upload_dir = Path(current_app.config["UPLOAD_DIR"])
    max_bytes = current_app.config["MAX_CONTENT_LENGTH"]

    try:
        saved = complaint_routes._save_evidence_files(files, ev_type, ipfs_service, upload_dir, max_bytes)
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400

    with session_scope() as session:
        comp = session.query(Complaint).filter(Complaint.id == complaint_id).first()
        if not comp:
            for s in saved:
                (upload_dir / s["stored_filename"]).unlink(missing_ok=True)
            return jsonify({"error": "Complaint not found."}), 404
        for s in saved:
            session.add(
                ComplaintEvidence(
                    complaint_id=comp.id,
                    uploaded_by=uid,
                    evidence_type=s["evidence_type"],
                    original_filename=s["original_filename"],
                    stored_filename=s["stored_filename"],
                    mime_type=s["mime_type"],
                    file_size_bytes=s["file_size_bytes"],
                    sha256_hash=s["sha256_hash"],
                    ipfs_cid=s["ipfs_cid"],
                    storage_mode=s["storage_mode"],
                )
            )
        record_audit_log(
            session, actor_id=uid, actor_role=role, action="OFFICER_EVIDENCE_UPLOADED",
            resource_type="complaint", resource_id=comp.tracking_code, details={"count": len(saved), "type": ev_type},
        )
        session.flush()
        session.refresh(comp)
        return jsonify({"complaint": comp.to_dict(include_details=True, viewer_role=role, viewer_id=uid)}), 201


# ---------------------------------------------------------------------------
# ADMIN (/api/v1/admin/...)
# ---------------------------------------------------------------------------
@v1_bp.get("/admin/dashboard")
@role_required("admin", "auditor")
def v1_admin_dashboard():
    with session_scope() as session:
        payload = build_analytics_payload(
            session,
            start_date=request.args.get("start_date"),
            end_date=request.args.get("end_date"),
            department_id=request.args.get("department_id", type=int),
        )
        payload["recent_escalations"] = [
            e.to_dict()
            for e in session.query(EscalationHistory).order_by(EscalationHistory.created_at.desc()).limit(10).all()
        ]
        return jsonify(payload)


@v1_bp.get("/admin/users")
@role_required("admin", "auditor")
def v1_admin_users():
    return admin_routes.list_users()


@v1_bp.post("/admin/officers")
@role_required("admin")
def v1_admin_create_officer():
    # Admin dedicated officer creation endpoint (forces role='officer' server-side)
    raw = request.get_json(silent=True) or {}
    raw["role"] = "officer"
    return admin_routes.create_user_record(raw, current_user_id(), get_jwt().get("role"))


@v1_bp.put("/admin/users/<int:user_id>")
@role_required("admin")
def v1_admin_update_user(user_id: int):
    return admin_routes.update_user(user_id)


@v1_bp.get("/admin/departments")
def v1_admin_list_departments():
    return admin_routes.list_departments()


@v1_bp.post("/admin/departments")
@role_required("admin")
def v1_admin_create_department():
    return admin_routes.create_department()


@v1_bp.put("/admin/departments/<int:dept_id>")
@role_required("admin")
def v1_admin_update_department(dept_id: int):
    return admin_routes.update_department(dept_id)


@v1_bp.get("/admin/complaints")
@role_required("admin", "auditor")
def v1_admin_complaints():
    return complaint_routes.list_complaints()


@v1_bp.post("/admin/complaints/<int:complaint_id>/assign")
@role_required("admin")
def v1_admin_assign_complaint(complaint_id: int):
    return admin_routes.assign_complaint(complaint_id)


@v1_bp.get("/admin/analytics")
@role_required("admin", "auditor")
def v1_admin_analytics():
    start_date = request.args.get("start_date")
    end_date = request.args.get("end_date")
    dept_id = request.args.get("department_id", type=int)
    with session_scope() as session:
        return jsonify(build_analytics_payload(session, start_date, end_date, dept_id))


@v1_bp.get("/admin/analytics/report.pdf")
@role_required("admin", "auditor")
def v1_admin_analytics_pdf():
    start_date = request.args.get("start_date")
    end_date = request.args.get("end_date")
    dept_id = request.args.get("department_id", type=int)
    with session_scope() as session:
        payload = build_analytics_payload(session, start_date, end_date, dept_id)
    pdf_bytes = generate_analytics_pdf(payload)
    return Response(
        pdf_bytes,
        mimetype="application/pdf",
        headers={"Content-Disposition": 'attachment; filename="civicledger-analytics-report.pdf"'},
    )


@v1_bp.get("/admin/audit-logs")
@role_required("admin", "auditor")
def v1_admin_audit_logs():
    return admin_routes.list_audit_logs()


@v1_bp.get("/admin/escalations")
@role_required("admin", "auditor", "officer")
def v1_admin_escalations():
    return admin_routes.list_escalations()


# ---------------------------------------------------------------------------
# BLOCKCHAIN (/api/v1/blockchain/...)
# ---------------------------------------------------------------------------
@v1_bp.get("/blockchain/network")
def v1_blockchain_network():
    return blockchain_routes.blockchain_status()


@v1_bp.get("/blockchain/verify/<identifier>")
def v1_blockchain_verify(identifier: str):
    return v1_public_verify(identifier)


@v1_bp.get("/blockchain/history/<identifier>")
def v1_blockchain_history(identifier: str):
    uid, role = _optional_jwt_claims()
    bc = current_app.extensions["blockchain_service"]

    with session_scope() as session:
        comp = _lookup_complaint(session, identifier)
        if not comp:
            return jsonify({"error": "Complaint not found."}), 404
        if not comp.is_public:
            if uid is None or (uid != comp.citizen_id and role not in ("admin", "officer", "auditor")):
                return jsonify({"error": "Forbidden: private complaint."}), 403
        db_txs = [
            {**t.to_dict(), "network_name": CHAIN_NAMES.get(t.chain_id, f"EVM #{t.chain_id}"), "explorer_url": _explorer_link(t.chain_id, t.tx_hash)}
            for t in comp.blockchain_txs
        ]
        on_chain_trail = []
        if comp.blockchain_status == "CONFIRMED" and comp.on_chain_id:
            try:
                proof = bc.verify_complaint(comp.on_chain_id, comp.complaint_hash)
                on_chain_trail = proof.get("audit_trail", [])
            except Exception:
                pass
        return jsonify(
            {
                "tracking_code": comp.tracking_code,
                "blockchain_status": comp.blockchain_status,
                "transactions": db_txs,
                "on_chain_audit_trail": on_chain_trail,
            }
        )


@v1_bp.get("/blockchain/transaction/<tx_hash>")
def v1_blockchain_tx(tx_hash: str):
    clean_hash = sanitize_text(tx_hash, 66)
    with session_scope() as session:
        tx = session.query(BlockchainTransaction).filter(BlockchainTransaction.tx_hash == clean_hash).first()
        if not tx:
            return jsonify({"error": f"Transaction '{clean_hash}' not found in CivicLedger records."}), 404
        data = {
            **tx.to_dict(),
            "tracking_code": tx.complaint.tracking_code if tx.complaint else None,
            "network_name": CHAIN_NAMES.get(tx.chain_id, f"EVM #{tx.chain_id}"),
            "explorer_url": _explorer_link(tx.chain_id, tx.tx_hash),
        }
        return jsonify({"transaction": data})


@v1_bp.post("/blockchain/retry/<identifier>")
@role_required("admin", "officer")
def v1_blockchain_retry(identifier: str):
    uid = current_user_id()
    role = get_jwt().get("role")
    bc_service = current_app.extensions["blockchain_service"]

    with session_scope() as session:
        comp = _lookup_complaint(session, identifier)
        if not comp:
            return jsonify({"error": "Complaint not found."}), 404
        outbox = (
            session.query(BlockchainOutbox)
            .filter(BlockchainOutbox.complaint_id == comp.id, BlockchainOutbox.status != "CONFIRMED")
            .order_by(BlockchainOutbox.created_at.desc())
            .first()
        )
        if not outbox:
            return jsonify({"message": "Complaint already confirmed or has no pending outbox entry.", "blockchain_status": comp.blockchain_status})
        res = retry_outbox_entry(session, outbox, bc_service)
        record_audit_log(
            session, actor_id=uid, actor_role=role, action="BLOCKCHAIN_V1_RETRY",
            resource_type="complaint", resource_id=comp.tracking_code, details=res,
        )
        return jsonify(res), (200 if res.get("status") == "CONFIRMED" else 503)


# ---------------------------------------------------------------------------
# MAPS (/api/v1/maps/...)
# ---------------------------------------------------------------------------
@v1_bp.get("/maps/complaints")
def v1_maps_complaints():
    dept_id = request.args.get("department_id", type=int)
    category = sanitize_text(request.args.get("category"), 100)
    status_flt = sanitize_text(request.args.get("status"), 32)
    with session_scope() as session:
        q = session.query(Complaint).filter(Complaint.is_public.is_(True), Complaint.latitude.isnot(None))
        if dept_id:
            q = q.filter(Complaint.department_id == dept_id)
        if category:
            q = q.filter(Complaint.category == category)
        if status_flt:
            q = q.filter(Complaint.status == status_flt)
        rows = q.order_by(Complaint.created_at.desc()).limit(300).all()
        return jsonify({"markers": [c.to_dict(viewer_role="public") for c in rows], "count": len(rows)})


@v1_bp.get("/maps/heatmap")
def v1_maps_heatmap():
    dept_id = request.args.get("department_id", type=int)
    with session_scope() as session:
        q = session.query(Complaint).filter(Complaint.is_public.is_(True), Complaint.latitude.isnot(None))
        if dept_id:
            q = q.filter(Complaint.department_id == dept_id)
        rows = q.all()
        buckets = defaultdict(lambda: {"lat_sum": 0.0, "lng_sum": 0.0, "count": 0, "critical": 0})
        for c in rows:
            lat = round(c.latitude, 2) if not c.share_exact_location else c.latitude
            lng = round(c.longitude, 2) if not c.share_exact_location else c.longitude
            key = f"{round(lat * 40)}_{round(lng * 40)}"
            buckets[key]["lat_sum"] += lat
            buckets[key]["lng_sum"] += lng
            buckets[key]["count"] += 1
            if c.priority in ("high", "critical"):
                buckets[key]["critical"] += 1
        zones = [
            {
                "latitude": round(b["lat_sum"] / b["count"], 6),
                "longitude": round(b["lng_sum"] / b["count"], 6),
                "intensity": b["count"],
                "high_priority_count": b["critical"],
            }
            for b in buckets.values()
        ]
        return jsonify({"heatmap": zones, "total_plotted": len(rows)})


# ---------------------------------------------------------------------------
# NOTIFICATIONS (/api/v1/notifications/...)
# ---------------------------------------------------------------------------
@v1_bp.get("/notifications")
@jwt_required()
def v1_notifications():
    return auth_routes.list_notifications()


@v1_bp.put("/notifications/<int:notif_id>/read")
@jwt_required()
def v1_notification_read(notif_id: int):
    return auth_routes.mark_notification_read(notif_id)


@v1_bp.put("/notifications/read-all")
@jwt_required()
def v1_notifications_read_all():
    return auth_routes.mark_all_notifications_read()
