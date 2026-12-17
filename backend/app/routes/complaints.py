import io
import json
import secrets
from datetime import datetime, timedelta, timezone
from pathlib import Path

from flask import Blueprint, Response, current_app, jsonify, redirect, request, send_from_directory
from flask_jwt_extended import get_jwt, jwt_required, verify_jwt_in_request
from reportlab.graphics import renderPDF
from reportlab.graphics.barcode import qr
from reportlab.graphics.shapes import Drawing
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas
from sqlalchemy import or_

from ..db import session_scope
from ..models import (
    AIPrediction,
    BlockchainTransaction,
    Complaint,
    ComplaintAssignment,
    ComplaintCategory,
    ComplaintEvidence,
    ComplaintFeedback,
    ComplaintStatusHistory,
    ComplaintUpvote,
    Department,
    Notification,
    User,
)
from ..schemas import (
    AssignmentResponseSchema,
    ComplaintStatusUpdateSchema,
    EscalateSchema,
    FeedbackSchema,
    OfficerEscalationRequestSchema,
    ReopenSchema,
    validate_payload,
)
from ..security import (
    compute_citizen_hash,
    compute_complaint_keccak_hash,
    compute_text_digest,
    current_user_id,
    record_audit_log,
    role_required,
    sanitize_text,
    validate_and_save_upload,
)
from ..services.blockchain_service import BlockchainUnavailableError
from ..services.escalation_worker import get_sla_settings
from ..services.outbox_service import dispatch_register_complaint

complaints_bp = Blueprint("complaints", __name__, url_prefix="/api/complaints")

ALLOWED_STATUSES = {
    "submitted",
    "under_review",
    "verified",
    "assigned",
    "in_progress",
    "resolved",
    "citizen_confirmation",
    "closed",
    "rejected",
    "reopened",
    "escalated",
}
ALLOWED_PRIORITIES = {"low", "medium", "high", "critical"}

# Business rule state machine for validated status transitions
VALID_TRANSITIONS = {
    "submitted": {"under_review", "verified", "assigned", "in_progress", "rejected", "escalated"},
    "under_review": {"verified", "assigned", "in_progress", "rejected", "escalated"},
    "verified": {"assigned", "in_progress", "rejected", "escalated"},
    "assigned": {"under_review", "in_progress", "resolved", "rejected", "escalated"},
    "in_progress": {"resolved", "citizen_confirmation", "rejected", "escalated"},
    "resolved": {"citizen_confirmation", "closed", "reopened", "escalated"},
    "citizen_confirmation": {"closed", "reopened", "escalated"},
    "closed": {"reopened", "escalated"},
    "rejected": {"reopened", "escalated"},
    "reopened": {"under_review", "verified", "assigned", "in_progress", "escalated", "rejected"},
    "escalated": {"under_review", "assigned", "in_progress", "resolved", "closed", "rejected"},
}


def _generate_tracking_code(session) -> str:
    year = datetime.now(timezone.utc).year
    for _ in range(10):
        code = f"CLG-{year}-{secrets.randbelow(900000) + 100000}"
        if not session.query(Complaint.id).filter(Complaint.tracking_code == code).first():
            return code
    return f"CLG-{year}-{secrets.token_hex(3).upper()}"


def _notify_user(session, user: User, complaint_id: int, subject: str, message: str):
    email_svc = current_app.extensions["email_service"]
    email_status = email_svc.send_email(user.email, subject, message)
    session.add(
        Notification(
            user_id=user.id,
            complaint_id=complaint_id,
            channel="in_app",
            subject=subject,
            message=message,
            delivery_status="delivered",
        )
    )
    if email_status == "delivered":
        session.add(
            Notification(
                user_id=user.id,
                complaint_id=complaint_id,
                channel="email",
                subject=subject,
                message=message,
                delivery_status="delivered",
            )
        )


def _save_evidence_files(files, evidence_type: str, ipfs_service, upload_dir: Path, max_bytes: int):
    saved = []
    for f in files[:3]:
        if f and f.filename:
            item = validate_and_save_upload(f, upload_dir, max_bytes)
            ipfs_res = ipfs_service.pin_bytes(item["original_filename"], item["data"], item["mime_type"])
            item["ipfs_cid"] = ipfs_res.get("ipfs_cid")
            item["storage_mode"] = ipfs_res.get("storage_mode", "local_sha256")
            item["evidence_type"] = evidence_type
            saved.append(item)
    return saved


@complaints_bp.get("")
def list_complaints():
    verify_jwt_in_request(optional=True)
    claims = get_jwt() or {}
    uid = claims.get("sub")
    role = claims.get("role")

    status = sanitize_text(request.args.get("status"), 32).lower()
    category = sanitize_text(request.args.get("category"), 100)
    priority = sanitize_text(request.args.get("priority"), 24).lower()
    city = sanitize_text(request.args.get("city"), 80)
    search = sanitize_text(request.args.get("search"), 120)
    mine_only = request.args.get("mine", "").lower() == "true"
    department_id = request.args.get("department_id", type=int)
    page = max(1, request.args.get("page", default=1, type=int))
    per_page = min(50, max(1, request.args.get("per_page", default=12, type=int)))

    with session_scope() as session:
        query = session.query(Complaint)

        if mine_only:
            if not uid:
                return jsonify({"error": "Authentication required for mine=true."}), 401
            query = query.filter(Complaint.citizen_id == int(uid))
        elif role not in ("admin", "auditor", "officer"):
            if uid:
                query = query.filter(or_(Complaint.is_public.is_(True), Complaint.citizen_id == int(uid)))
            else:
                query = query.filter(Complaint.is_public.is_(True))

        if status and status in ALLOWED_STATUSES:
            query = query.filter(Complaint.status == status)
        if category:
            query = query.filter(Complaint.category == category)
        if priority and priority in ALLOWED_PRIORITIES:
            query = query.filter(Complaint.priority == priority)
        if city:
            query = query.filter(Complaint.city.ilike(f"%{city}%"))
        if department_id:
            query = query.filter(Complaint.department_id == department_id)
        if search:
            like_term = f"%{search}%"
            query = query.filter(
                or_(
                    Complaint.tracking_code.ilike(like_term),
                    Complaint.title.ilike(like_term),
                    Complaint.description.ilike(like_term),
                    Complaint.location_address.ilike(like_term),
                    Complaint.ward_number.ilike(like_term),
                )
            )

        total = query.count()
        items = (
            query.order_by(Complaint.created_at.desc())
            .offset((page - 1) * per_page)
            .limit(per_page)
            .all()
        )
        return jsonify(
            {
                "complaints": [c.to_dict(viewer_role=role, viewer_id=uid) for c in items],
                "pagination": {
                    "page": page,
                    "per_page": per_page,
                    "total": total,
                    "total_pages": max(1, (total + per_page - 1) // per_page),
                },
            }
        )


@complaints_bp.get("/departments")
def list_public_departments():
    with session_scope() as session:
        depts = session.query(Department).filter(Department.is_active.is_(True)).order_by(Department.name.asc()).all()
        return jsonify({"departments": [d.to_dict() for d in depts]})


@complaints_bp.get("/categories")
def list_public_categories():
    with session_scope() as session:
        cats = (
            session.query(ComplaintCategory)
            .filter(ComplaintCategory.is_active.is_(True))
            .order_by(ComplaintCategory.id.asc())
            .all()
        )
        return jsonify({"categories": [c.to_dict() for c in cats]})


@complaints_bp.post("")
@jwt_required()
def create_complaint():
    uid = current_user_id()
    role = get_jwt().get("role")

    if request.content_type and (
        "multipart/form-data" in request.content_type
        or "application/x-www-form-urlencoded" in request.content_type
    ):
        data = request.form
        files = request.files.getlist("evidence")
    else:
        data = request.get_json(silent=True) or {}
        files = []

    title = sanitize_text(data.get("title"), 200)
    description = sanitize_text(data.get("description"), 4000)
    category_override = sanitize_text(data.get("category"), 100)
    dept_id_override = data.get("department_id")
    priority_override = sanitize_text(data.get("priority"), 24).lower()
    location_address = sanitize_text(data.get("location_address"), 255)
    ward_number = sanitize_text(data.get("ward_number"), 32)
    city = sanitize_text(data.get("city"), 80) or "Vasai-Virar"
    state = sanitize_text(data.get("state"), 80) or "Maharashtra"
    pincode = sanitize_text(data.get("pincode"), 10)
    is_public_raw = str(data.get("is_public", "true")).lower()
    is_public = is_public_raw not in ("false", "0", "no")
    share_exact_raw = str(data.get("share_exact_location", "true")).lower()
    share_exact_location = share_exact_raw not in ("false", "0", "no")

    lat_val = data.get("latitude")
    lng_val = data.get("longitude")
    latitude = float(lat_val) if lat_val not in (None, "", "null") else None
    longitude = float(lng_val) if lng_val not in (None, "", "null") else None

    if len(title) < 5:
        return jsonify({"error": "Title must be at least 5 characters."}), 400
    if len(description) < 15:
        return jsonify({"error": "Description must be at least 15 characters."}), 400
    if len(location_address) < 5:
        return jsonify({"error": "Location address is required."}), 400

    ai_engine = current_app.extensions["ai_engine"]
    bc_service = current_app.extensions["blockchain_service"]
    ipfs_service = current_app.extensions["ipfs_service"]
    upload_dir = Path(current_app.config["UPLOAD_DIR"])
    max_bytes = current_app.config["MAX_CONTENT_LENGTH"]

    saved_uploads = []
    try:
        saved_uploads = _save_evidence_files(files, "submission", ipfs_service, upload_dir, max_bytes)
    except ValueError as exc:
        for s in saved_uploads:
            (upload_dir / s["stored_filename"]).unlink(missing_ok=True)
        return jsonify({"error": str(exc)}), 400

    with session_scope() as session:
        citizen = session.query(User).filter(User.id == uid).first()
        if not citizen:
            return jsonify({"error": "Authenticated user not found."}), 404

        recent_open = (
            session.query(Complaint)
            .filter(
                Complaint.is_public.is_(True),
                Complaint.status.notin_(["resolved", "citizen_confirmation", "closed", "rejected"]),
            )
            .order_by(Complaint.created_at.desc())
            .limit(150)
            .all()
        )
        sla_overrides = get_sla_settings(session)
        ai_result = ai_engine.predict(
            title=title,
            description=description,
            location_address=location_address,
            latitude=latitude,
            longitude=longitude,
            city=city,
            ward_number=ward_number,
            sla_overrides=sla_overrides,
            existing_complaints=[
                {
                    "id": c.id,
                    "tracking_code": c.tracking_code,
                    "title": c.title,
                    "description": c.description,
                    "category": c.category,
                    "location_address": c.location_address,
                    "city": c.city,
                    "ward_number": c.ward_number,
                    "latitude": c.latitude,
                    "longitude": c.longitude,
                    "status": c.status,
                }
                for c in recent_open
            ],
        )

        final_category = category_override if category_override else ai_result["predicted_category"]
        final_priority = (
            priority_override if priority_override in ALLOWED_PRIORITIES else ai_result["predicted_priority"]
        )

        dept = None
        if dept_id_override not in (None, "", "null"):
            dept = session.query(Department).filter(Department.id == int(dept_id_override)).first()
        if not dept:
            cat_row = session.query(ComplaintCategory).filter(ComplaintCategory.name == final_category).first()
            if cat_row and cat_row.default_department_id:
                dept = session.query(Department).filter(Department.id == cat_row.default_department_id).first()
        if not dept:
            dept = (
                session.query(Department)
                .filter(Department.code == ai_result["recommended_department_code"])
                .first()
            ) or session.query(Department).first()

        if not dept:
            return jsonify({"error": "No active departments configured in database."}), 500

        officer = (
            session.query(User)
            .filter(
                User.role == "officer",
                User.department_id == dept.id,
                User.is_active.is_(True),
            )
            .order_by(User.id.asc())
            .first()
        )

        tracking_code = _generate_tracking_code(session)
        sla_hours = int(sla_overrides.get(final_priority, ai_result["recommended_sla_hours"]))
        now_utc = datetime.now(timezone.utc).replace(tzinfo=None)
        sla_deadline = now_utc + timedelta(hours=sla_hours)

        schema_version = "clg-hash-v1"
        complaint_hash = compute_complaint_keccak_hash(
            tracking_code=tracking_code,
            title=title,
            description=description,
            category=final_category,
            city=city,
            ward_number=ward_number,
            citizen_id=uid,
            schema_version=schema_version,
        )

        evidence_digest = ""
        if saved_uploads:
            first_up = saved_uploads[0]
            evidence_digest = (
                f"ipfs:{first_up['ipfs_cid']}"
                if first_up["ipfs_cid"]
                else f"sha256:{first_up['sha256_hash']}"
            )

        complaint = Complaint(
            tracking_code=tracking_code,
            citizen_id=uid,
            department_id=dept.id,
            assigned_officer_id=officer.id if officer else None,
            assignment_status="pending" if officer else "unassigned",
            title=title,
            description=description,
            category=final_category,
            ai_predicted_category=ai_result["predicted_category"],
            ai_confidence=ai_result["confidence"],
            priority=final_priority,
            ai_priority_score=ai_result["urgency_score"],
            status="submitted",
            location_address=location_address,
            ward_number=ward_number or None,
            city=city,
            state=state,
            pincode=pincode or None,
            latitude=latitude,
            longitude=longitude,
            share_exact_location=share_exact_location,
            complaint_hash=complaint_hash,
            hash_schema_version=schema_version,
            blockchain_status="PENDING",
            is_public=is_public,
            sla_hours=sla_hours,
            sla_deadline=sla_deadline,
        )
        session.add(complaint)
        session.flush()
        if officer:
            session.add(
                ComplaintAssignment(
                    complaint_id=complaint.id,
                    department_id=dept.id,
                    officer_id=officer.id,
                    status="pending",
                    remarks="Auto-assigned on grievance registration.",
                )
            )

        for s in saved_uploads:
            session.add(
                ComplaintEvidence(
                    complaint_id=complaint.id,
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

        session.add(
            ComplaintStatusHistory(
                complaint_id=complaint.id,
                actor_id=uid,
                old_status=None,
                new_status="submitted",
                remarks=f"Complaint submitted and routed to {dept.name}.",
                remark_digest=compute_text_digest("INITIAL_SUBMISSION"),
                on_chain_tx_hash=None,
                block_number=None,
            )
        )

        session.add(
            AIPrediction(
                complaint_id=complaint.id,
                predicted_category=ai_result["predicted_category"],
                confidence=ai_result["confidence"],
                predicted_priority=ai_result["predicted_priority"],
                urgency_score=ai_result["urgency_score"],
                summary=ai_result.get("summary"),
                prediction_method=ai_result.get("prediction_method", "local_ml_tfidf_model"),
                priority_explanation_json=json.dumps(ai_result.get("priority_explanation", [])),
                top_keywords_json=json.dumps(ai_result["top_keywords"]),
                duplicate_candidates_json=json.dumps(ai_result["duplicate_candidates"]),
                model_version=ai_result["model_version"],
            )
        )

        # Reliable Transaction Outbox: submit & verify receipt; on failure keep DB record safely as FAILED for retry
        outbox = dispatch_register_complaint(session, complaint, evidence_digest, bc_service)

        tx_note = (
            f"Anchored on-chain (Tx: {complaint.on_chain_tx_hash[:18]}...)"
            if complaint.blockchain_status == "CONFIRMED"
            else f"Saved in DB; blockchain status {complaint.blockchain_status} (queued in outbox for retry)"
        )
        _notify_user(
            session,
            citizen,
            complaint.id,
            f"Complaint Registered: {tracking_code}",
            f"Your grievance '{title}' has been assigned to {dept.name}. {tx_note}.",
        )
        if officer:
            _notify_user(
                session,
                officer,
                complaint.id,
                f"New Grievance Assigned: {tracking_code}",
                f"[{final_priority.upper()}] {title} — SLA deadline: {sla_hours}h.",
            )
        else:
            admins = session.query(User).filter(User.role == "admin", User.is_active.is_(True)).all()
            for adm in admins:
                _notify_user(
                    session,
                    adm,
                    complaint.id,
                    f"Unassigned Complaint: {tracking_code}",
                    f"No active officer in {dept.name}; manual assignment needed.",
                )

        if final_priority == "critical":
            admins = session.query(User).filter(User.role == "admin", User.is_active.is_(True)).all()
            for adm in admins:
                _notify_user(
                    session,
                    adm,
                    complaint.id,
                    f"Critical Grievance Alert: {tracking_code}",
                    f"{title} ({city}) requires urgent attention within {sla_hours}h.",
                )

        record_audit_log(
            session,
            actor_id=uid,
            actor_role=role,
            action="COMPLAINT_CREATED",
            resource_type="complaint",
            resource_id=complaint.tracking_code,
            details={
                "blockchain_status": complaint.blockchain_status,
                "on_chain_id": complaint.on_chain_id,
                "tx_hash": complaint.on_chain_tx_hash,
                "outbox_id": outbox.id,
                "department": dept.code,
            },
        )

        session.flush()
        session.refresh(complaint)
        return jsonify({"complaint": complaint.to_dict(include_details=True), "ai_analysis": ai_result}), 201


@complaints_bp.get("/<identifier>")
def get_complaint(identifier: str):
    verify_jwt_in_request(optional=True)
    claims = get_jwt() or {}
    uid = claims.get("sub")
    role = claims.get("role")

    with session_scope() as session:
        if identifier.isdigit():
            complaint = session.query(Complaint).filter(Complaint.id == int(identifier)).first()
        else:
            complaint = (
                session.query(Complaint)
                .filter(Complaint.tracking_code == identifier.strip().upper())
                .first()
            )

        if not complaint:
            return jsonify({"error": "Complaint not found."}), 404

        if not complaint.is_public:
            if not uid or (int(uid) != complaint.citizen_id and role not in ("admin", "officer", "auditor")):
                return jsonify({"error": "Forbidden: private complaint."}), 403

        has_upvoted = False
        if uid:
            has_upvoted = (
                session.query(ComplaintUpvote.id)
                .filter(
                    ComplaintUpvote.complaint_id == complaint.id,
                    ComplaintUpvote.user_id == int(uid),
                )
                .first()
                is not None
            )

        payload = complaint.to_dict(include_details=True, viewer_role=role, viewer_id=uid)
        payload["viewer_has_upvoted"] = has_upvoted
        return jsonify({"complaint": payload})


@complaints_bp.get("/<int:complaint_id>/receipt.pdf")
def download_receipt_pdf(complaint_id: int):
    verify_jwt_in_request(optional=True)
    claims = get_jwt() or {}
    uid = claims.get("sub")
    role = claims.get("role")

    with session_scope() as session:
        complaint = session.query(Complaint).filter(Complaint.id == complaint_id).first()
        if not complaint:
            return jsonify({"error": "Complaint not found."}), 404
        if not complaint.is_public:
            if not uid or (int(uid) != complaint.citizen_id and role not in ("admin", "officer", "auditor")):
                return jsonify({"error": "Forbidden: private complaint."}), 403

        buf = io.BytesIO()
        pdf = canvas.Canvas(buf, pagesize=A4)
        width, height = A4

        pdf.setFillColorRGB(0.09, 0.23, 0.38)
        pdf.rect(0, height - 85, width, 85, fill=1, stroke=0)
        pdf.setFillColorRGB(1, 1, 1)
        pdf.setFont("Helvetica-Bold", 18)
        pdf.drawString(42, height - 42, "CIVICLEDGER — GRIEVANCE ACKNOWLEDGEMENT RECEIPT")
        pdf.setFont("Helvetica", 9.5)
        pdf.drawString(42, height - 62, "Independent Academic E-Governance Prototype | Blockchain Record Integrity Proof")

        pdf.setFillColorRGB(0.15, 0.20, 0.27)
        y = height - 120
        lines = [
            ("Tracking Code:", complaint.tracking_code),
            ("Title:", complaint.title[:85]),
            ("Category:", complaint.category),
            ("Assigned Department:", complaint.department.name if complaint.department else "N/A"),
            ("Current Status:", complaint.status.replace("_", " ").upper()),
            ("Priority:", complaint.priority.upper()),
            ("Citizen Name:", complaint.citizen.full_name if complaint.citizen else "N/A"),
            ("Location:", f"{complaint.location_address}, {complaint.city}, {complaint.state}"[:85]),
            ("Created At (UTC):", complaint.created_at.isoformat() if complaint.created_at else ""),
            ("SLA Deadline (UTC):", complaint.sla_deadline.isoformat() if complaint.sla_deadline else ""),
            ("On-Chain Registry ID:", f"#{complaint.on_chain_id}" if complaint.on_chain_id else "Pending"),
            ("Keccak-256 Data Hash:", complaint.complaint_hash),
            ("Blockchain Tx Hash:", complaint.on_chain_tx_hash or "N/A"),
        ]
        for label, val in lines:
            pdf.setFont("Helvetica-Bold", 10)
            pdf.drawString(42, y, label)
            pdf.setFont("Helvetica", 10)
            pdf.drawString(185, y, str(val))
            y -= 24

        pdf.setFont("Helvetica-Oblique", 8.5)
        pdf.drawString(
            42,
            50,
            "Disclaimer: Independent academic prototype. Verify integrity anytime via QR or /public/verify.",
        )

        # Embed QR code linking directly to read-only public QR verification page
        frontend_base = (current_app.config.get("FRONTEND_BASE_URL") or "").strip().rstrip("/")
        base_url = frontend_base or request.host_url.rstrip("/")
        verify_url = f"{base_url}/public/verify/{complaint.tracking_code}"
        qr_widget = qr.QrCodeWidget(verify_url)
        bounds = qr_widget.getBounds()
        q_w = bounds[2] - bounds[0]
        q_h = bounds[3] - bounds[1]
        qr_size = 92
        d = Drawing(qr_size, qr_size, transform=[qr_size / q_w, 0, 0, qr_size / q_h, 0, 0])
        d.add(qr_widget)
        renderPDF.draw(d, pdf, width - 135, 72)
        pdf.setFont("Helvetica", 7.5)
        pdf.drawString(width - 135, 62, "Scan for Public Verify")

        pdf.showPage()
        pdf.save()

        pdf_bytes = buf.getvalue()
        return Response(
            pdf_bytes,
            mimetype="application/pdf",
            headers={
                "Content-Disposition": f'attachment; filename="{complaint.tracking_code}-receipt.pdf"',
                "X-Content-Type-Options": "nosniff",
            },
        )


@complaints_bp.post("/<int:complaint_id>/upvote")
@jwt_required()
def upvote_complaint(complaint_id: int):
    uid = current_user_id()
    role = get_jwt().get("role")
    bc_service = current_app.extensions["blockchain_service"]

    with session_scope() as session:
        complaint = session.query(Complaint).filter(Complaint.id == complaint_id).first()
        if not complaint:
            return jsonify({"error": "Complaint not found."}), 404

        existing = (
            session.query(ComplaintUpvote)
            .filter(
                ComplaintUpvote.complaint_id == complaint.id,
                ComplaintUpvote.user_id == uid,
            )
            .first()
        )
        if existing:
            return jsonify({"error": "You have already upvoted this complaint."}), 409

        if not complaint.on_chain_id:
            return jsonify({"error": "Complaint lacks an on-chain ID."}), 400

        citizen_hash = compute_citizen_hash(uid)
        try:
            receipt = bc_service.upvote_complaint(complaint.on_chain_id, citizen_hash)
        except BlockchainUnavailableError as exc:
            return jsonify({"error": str(exc), "code": "BLOCKCHAIN_UNAVAILABLE"}), 503

        session.add(
            ComplaintUpvote(
                complaint_id=complaint.id,
                user_id=uid,
                citizen_hash=citizen_hash,
                on_chain_tx_hash=receipt["tx_hash"],
            )
        )
        complaint.upvote_count += 1

        session.add(
            BlockchainTransaction(
                complaint_id=complaint.id,
                tx_type="UPVOTE_COMPLAINT",
                tx_hash=receipt["tx_hash"],
                block_number=receipt["block_number"],
                gas_used=receipt["gas_used"],
                contract_address=receipt["contract_address"],
                chain_id=receipt["chain_id"],
                status="confirmed",
                payload_hash=citizen_hash,
            )
        )
        record_audit_log(
            session,
            actor_id=uid,
            actor_role=role,
            action="COMPLAINT_UPVOTED",
            resource_type="complaint",
            resource_id=complaint.tracking_code,
            details={"tx_hash": receipt["tx_hash"]},
        )

        return jsonify({"upvote_count": complaint.upvote_count, "blockchain_receipt": receipt})


@complaints_bp.post("/<int:complaint_id>/feedback")
@role_required("citizen")
def submit_citizen_feedback(complaint_id: int):
    uid = current_user_id()
    raw = request.get_json(silent=True) or {}
    payload, err = validate_payload(FeedbackSchema, raw)
    if err:
        return jsonify(err), 400

    bc_service = current_app.extensions["blockchain_service"]

    with session_scope() as session:
        complaint = session.query(Complaint).filter(Complaint.id == complaint_id).first()
        if not complaint:
            return jsonify({"error": "Complaint not found."}), 404
        if complaint.citizen_id != uid:
            return jsonify({"error": "Forbidden: only the filing citizen can submit feedback."}), 403
        if complaint.status not in ("resolved", "citizen_confirmation", "closed"):
            return jsonify({"error": "Feedback can only be submitted after resolution."}), 400

        complaint.feedback_rating = payload["rating"]
        complaint.feedback_comment = sanitize_text(payload.get("comment"), 1000)
        complaint.feedback_submitted_at = datetime.now(timezone.utc).replace(tzinfo=None)
        fb = complaint.feedback_record or ComplaintFeedback(
            complaint_id=complaint.id, citizen_id=uid, rating=payload["rating"]
        )
        fb.rating = payload["rating"]
        fb.comment = complaint.feedback_comment
        fb.resolution_confirmed = bool(payload.get("confirm_close"))
        session.add(fb)

        if payload.get("confirm_close") and complaint.status in ("resolved", "citizen_confirmation"):
            remarks = f"Citizen confirmed resolution (Rating: {payload['rating']}/5). {complaint.feedback_comment}"
            digest = compute_text_digest(remarks)
            try:
                receipt = bc_service.update_status(complaint.on_chain_id, "closed", digest, "")
            except BlockchainUnavailableError as exc:
                return jsonify({"error": str(exc), "code": "BLOCKCHAIN_UNAVAILABLE"}), 503

            old_status = complaint.status
            complaint.status = "closed"
            session.add(
                ComplaintStatusHistory(
                    complaint_id=complaint.id,
                    actor_id=uid,
                    old_status=old_status,
                    new_status="closed",
                    remarks=remarks,
                    remark_digest=digest,
                    on_chain_tx_hash=receipt["tx_hash"],
                    block_number=receipt["block_number"],
                )
            )
            session.add(
                BlockchainTransaction(
                    complaint_id=complaint.id,
                    tx_type="CITIZEN_CLOSE",
                    tx_hash=receipt["tx_hash"],
                    block_number=receipt["block_number"],
                    gas_used=receipt["gas_used"],
                    contract_address=receipt["contract_address"],
                    chain_id=receipt["chain_id"],
                    status="confirmed",
                    payload_hash=digest,
                )
            )

        record_audit_log(
            session,
            actor_id=uid,
            actor_role="citizen",
            action="CITIZEN_FEEDBACK_SUBMITTED",
            resource_type="complaint",
            resource_id=complaint.tracking_code,
            details={"rating": complaint.feedback_rating, "closed": complaint.status == "closed"},
        )

        session.flush()
        session.refresh(complaint)
        return jsonify({"complaint": complaint.to_dict(include_details=True)})


@complaints_bp.post("/<int:complaint_id>/reopen")
@role_required("citizen", "admin")
def reopen_complaint(complaint_id: int):
    uid = current_user_id()
    role = get_jwt().get("role")
    raw = request.get_json(silent=True) or {}
    payload, err = validate_payload(ReopenSchema, raw)
    if err:
        return jsonify(err), 400

    reason = sanitize_text(payload["reason"], 255)
    bc_service = current_app.extensions["blockchain_service"]

    with session_scope() as session:
        complaint = session.query(Complaint).filter(Complaint.id == complaint_id).first()
        if not complaint:
            return jsonify({"error": "Complaint not found."}), 404
        if role == "citizen" and complaint.citizen_id != uid:
            return jsonify({"error": "Forbidden: only the filing citizen or admin may reopen."}), 403
        if "reopened" not in VALID_TRANSITIONS.get(complaint.status, set()):
            return jsonify({"error": f"Cannot reopen complaint currently in '{complaint.status}' state."}), 400

        digest = compute_text_digest(reason)
        try:
            receipt = bc_service.update_status(complaint.on_chain_id, "reopened", digest, "")
        except BlockchainUnavailableError as exc:
            return jsonify({"error": str(exc), "code": "BLOCKCHAIN_UNAVAILABLE"}), 503

        old_status = complaint.status
        complaint.status = "reopened"
        complaint.escalated = False
        complaint.reopen_count += 1
        complaint.reopen_reason = reason

        session.add(
            ComplaintStatusHistory(
                complaint_id=complaint.id,
                actor_id=uid,
                old_status=old_status,
                new_status="reopened",
                remarks=f"Reopen requested: {reason}",
                remark_digest=digest,
                on_chain_tx_hash=receipt["tx_hash"],
                block_number=receipt["block_number"],
            )
        )
        session.add(
            BlockchainTransaction(
                complaint_id=complaint.id,
                tx_type="REOPEN_COMPLAINT",
                tx_hash=receipt["tx_hash"],
                block_number=receipt["block_number"],
                gas_used=receipt["gas_used"],
                contract_address=receipt["contract_address"],
                chain_id=receipt["chain_id"],
                status="confirmed",
                payload_hash=digest,
            )
        )
        if complaint.assigned_officer:
            _notify_user(
                session,
                complaint.assigned_officer,
                complaint.id,
                f"Complaint Reopened: {complaint.tracking_code}",
                f"Citizen requested reopening: {reason}",
            )

        record_audit_log(
            session,
            actor_id=uid,
            actor_role=role,
            action="COMPLAINT_REOPENED",
            resource_type="complaint",
            resource_id=complaint.tracking_code,
            details={"reason": reason, "tx_hash": receipt["tx_hash"]},
        )
        session.flush()
        session.refresh(complaint)
        return jsonify({"complaint": complaint.to_dict(include_details=True), "blockchain_receipt": receipt})


@complaints_bp.post("/<int:complaint_id>/assignment-response")
@role_required("officer", "admin")
def respond_to_assignment(complaint_id: int):
    uid = current_user_id()
    role = get_jwt().get("role")
    raw = request.get_json(silent=True) or {}
    payload, err = validate_payload(AssignmentResponseSchema, raw)
    if err:
        return jsonify(err), 400

    action = payload["action"]
    reason = sanitize_text(payload.get("reason"), 255)
    if action == "reject" and len(reason) < 5:
        return jsonify({"error": "Provide a reason (minimum 5 characters) when rejecting an assignment."}), 400

    bc_service = current_app.extensions["blockchain_service"]

    with session_scope() as session:
        complaint = session.query(Complaint).filter(Complaint.id == complaint_id).first()
        if not complaint:
            return jsonify({"error": "Complaint not found."}), 404

        actor = session.query(User).filter(User.id == uid).first()
        if role == "officer" and actor.department_id and complaint.department_id != actor.department_id:
            return jsonify({"error": "Forbidden: complaint belongs to another department."}), 403

        if action == "accept":
            complaint.assignment_status = "accepted"
            complaint.assignment_reason = reason
            session.add(
                ComplaintAssignment(
                    complaint_id=complaint.id,
                    department_id=complaint.department_id,
                    officer_id=uid,
                    status="accepted",
                    remarks=reason,
                    responded_at=datetime.now(timezone.utc).replace(tzinfo=None),
                )
            ) or "Accepted by department officer."
            if not complaint.assigned_officer_id:
                complaint.assigned_officer_id = uid
            next_status = "in_progress" if "in_progress" in VALID_TRANSITIONS.get(complaint.status, set()) else None
            if next_status:
                digest = compute_text_digest(f"Assignment accepted: {complaint.assignment_reason}")
                try:
                    receipt = bc_service.update_status(complaint.on_chain_id, next_status, digest, "")
                except BlockchainUnavailableError as exc:
                    return jsonify({"error": str(exc), "code": "BLOCKCHAIN_UNAVAILABLE"}), 503
                old_st = complaint.status
                complaint.status = next_status
                session.add(
                    ComplaintStatusHistory(
                        complaint_id=complaint.id,
                        actor_id=uid,
                        old_status=old_st,
                        new_status=next_status,
                        remarks=f"Assignment accepted by {actor.full_name}. {reason}".strip(),
                        remark_digest=digest,
                        on_chain_tx_hash=receipt["tx_hash"],
                        block_number=receipt["block_number"],
                    )
                )
                session.add(
                    BlockchainTransaction(
                        complaint_id=complaint.id,
                        tx_type="ASSIGNMENT_ACCEPTED",
                        tx_hash=receipt["tx_hash"],
                        block_number=receipt["block_number"],
                        gas_used=receipt["gas_used"],
                        contract_address=receipt["contract_address"],
                        chain_id=receipt["chain_id"],
                        status="confirmed",
                        payload_hash=digest,
                    )
                )
        else:
            # Reject assignment -> return to under_review and clear assigned_officer_id
            complaint.assignment_status = "rejected"
            complaint.assignment_reason = reason
            complaint.assigned_officer_id = None
            session.add(
                ComplaintAssignment(
                    complaint_id=complaint.id,
                    department_id=complaint.department_id,
                    officer_id=uid,
                    status="rejected",
                    remarks=reason,
                    responded_at=datetime.now(timezone.utc).replace(tzinfo=None),
                )
            )
            target_st = "under_review" if "under_review" in VALID_TRANSITIONS.get(complaint.status, set()) else complaint.status
            digest = compute_text_digest(f"Assignment rejected: {reason}")
            tx_hash = None
            block_num = None
            if target_st != complaint.status:
                try:
                    receipt = bc_service.update_status(complaint.on_chain_id, target_st, digest, "")
                    tx_hash = receipt["tx_hash"]
                    block_num = receipt["block_number"]
                    session.add(
                        BlockchainTransaction(
                            complaint_id=complaint.id,
                            tx_type="ASSIGNMENT_REJECTED",
                            tx_hash=receipt["tx_hash"],
                            block_number=receipt["block_number"],
                            gas_used=receipt["gas_used"],
                            contract_address=receipt["contract_address"],
                            chain_id=receipt["chain_id"],
                            status="confirmed",
                            payload_hash=digest,
                        )
                    )
                except BlockchainUnavailableError as exc:
                    return jsonify({"error": str(exc), "code": "BLOCKCHAIN_UNAVAILABLE"}), 503
            old_st = complaint.status
            complaint.status = target_st
            session.add(
                ComplaintStatusHistory(
                    complaint_id=complaint.id,
                    actor_id=uid,
                    old_status=old_st,
                    new_status=target_st,
                    remarks=f"Assignment rejected by {actor.full_name}: {reason}",
                    remark_digest=digest,
                    on_chain_tx_hash=tx_hash,
                    block_number=block_num,
                )
            )
            admins = session.query(User).filter(User.role == "admin", User.is_active.is_(True)).all()
            for adm in admins:
                _notify_user(
                    session,
                    adm,
                    complaint.id,
                    f"Assignment Rejected: {complaint.tracking_code}",
                    f"Officer {actor.full_name} rejected assignment ({reason}). Reassignment required.",
                )

        record_audit_log(
            session,
            actor_id=uid,
            actor_role=role,
            action=f"ASSIGNMENT_{action.upper()}ED",
            resource_type="complaint",
            resource_id=complaint.tracking_code,
            details={"reason": reason},
        )
        session.flush()
        session.refresh(complaint)
        return jsonify({"complaint": complaint.to_dict(include_details=True)})


@complaints_bp.post("/<int:complaint_id>/request-escalation")
@role_required("officer", "admin")
def officer_request_escalation(complaint_id: int):
    uid = current_user_id()
    role = get_jwt().get("role")
    raw = request.get_json(silent=True) or {}
    payload, err = validate_payload(OfficerEscalationRequestSchema, raw)
    if err:
        return jsonify(err), 400

    mode = payload["mode"]
    reason = sanitize_text(payload["reason"], 255)
    bc_service = current_app.extensions["blockchain_service"]

    with session_scope() as session:
        complaint = session.query(Complaint).filter(Complaint.id == complaint_id).first()
        if not complaint:
            return jsonify({"error": "Complaint not found."}), 404

        actor = session.query(User).filter(User.id == uid).first()
        if role == "officer" and actor.department_id and complaint.department_id != actor.department_id:
            return jsonify({"error": "Forbidden: complaint belongs to another department."}), 403

        if mode == "escalate" and not complaint.escalated:
            digest = compute_text_digest(reason)
            try:
                receipt = bc_service.escalate_complaint(complaint.on_chain_id, digest)
            except BlockchainUnavailableError as exc:
                return jsonify({"error": str(exc), "code": "BLOCKCHAIN_UNAVAILABLE"}), 503
            old_st = complaint.status
            complaint.escalated = True
            complaint.escalation_reason = reason
            complaint.status = "escalated"
            session.add(
                ComplaintStatusHistory(
                    complaint_id=complaint.id,
                    actor_id=uid,
                    old_status=old_st,
                    new_status="escalated",
                    remarks=f"Officer requested escalation: {reason}",
                    remark_digest=digest,
                    on_chain_tx_hash=receipt["tx_hash"],
                    block_number=receipt["block_number"],
                )
            )
            session.add(
                BlockchainTransaction(
                    complaint_id=complaint.id,
                    tx_type="OFFICER_ESCALATION",
                    tx_hash=receipt["tx_hash"],
                    block_number=receipt["block_number"],
                    gas_used=receipt["gas_used"],
                    contract_address=receipt["contract_address"],
                    chain_id=receipt["chain_id"],
                    status="confirmed",
                    payload_hash=digest,
                )
            )
        else:
            complaint.assignment_reason = f"Reassignment requested by {actor.full_name}: {reason}"
            session.add(
                ComplaintStatusHistory(
                    complaint_id=complaint.id,
                    actor_id=uid,
                    old_status=complaint.status,
                    new_status=complaint.status,
                    remarks=complaint.assignment_reason,
                    remark_digest=compute_text_digest(complaint.assignment_reason),
                )
            )

        admins = session.query(User).filter(User.role == "admin", User.is_active.is_(True)).all()
        for adm in admins:
            _notify_user(
                session,
                adm,
                complaint.id,
                f"Officer {mode.title()} Request: {complaint.tracking_code}",
                f"{actor.full_name}: {reason}",
            )

        record_audit_log(
            session,
            actor_id=uid,
            actor_role=role,
            action=f"OFFICER_REQUEST_{mode.upper()}",
            resource_type="complaint",
            resource_id=complaint.tracking_code,
            details={"reason": reason},
        )
        session.flush()
        session.refresh(complaint)
        return jsonify({"complaint": complaint.to_dict(include_details=True)})


@complaints_bp.patch("/<int:complaint_id>/status")
@role_required("officer", "admin")
def update_complaint_status(complaint_id: int):
    uid = current_user_id()
    claims = get_jwt()
    role = claims.get("role")

    if request.content_type and "multipart/form-data" in request.content_type:
        data = request.form
        before_files = request.files.getlist("before_evidence")
        after_files = request.files.getlist("after_evidence")
        res_files = request.files.getlist("evidence")
    else:
        data = request.get_json(silent=True) or {}
        before_files, after_files, res_files = [], [], []

    validated, err = validate_payload(
        ComplaintStatusUpdateSchema,
        {
            "status": sanitize_text(data.get("status"), 32).lower(),
            "remarks": sanitize_text(data.get("remarks"), 2000),
            "assigned_officer_id": int(data["assigned_officer_id"]) if data.get("assigned_officer_id") else None,
        },
    )
    if err:
        return jsonify(err), 400

    new_status = validated["status"]
    remarks = validated["remarks"]
    assigned_officer_id = validated.get("assigned_officer_id")

    bc_service = current_app.extensions["blockchain_service"]
    ipfs_service = current_app.extensions["ipfs_service"]
    upload_dir = Path(current_app.config["UPLOAD_DIR"])
    max_bytes = current_app.config["MAX_CONTENT_LENGTH"]

    saved_uploads = []
    try:
        saved_uploads.extend(_save_evidence_files(before_files, "before", ipfs_service, upload_dir, max_bytes))
        saved_uploads.extend(_save_evidence_files(after_files, "after", ipfs_service, upload_dir, max_bytes))
        saved_uploads.extend(_save_evidence_files(res_files, "resolution", ipfs_service, upload_dir, max_bytes))
    except ValueError as exc:
        for s in saved_uploads:
            (upload_dir / s["stored_filename"]).unlink(missing_ok=True)
        return jsonify({"error": str(exc)}), 400

    with session_scope() as session:
        complaint = session.query(Complaint).filter(Complaint.id == complaint_id).first()
        if not complaint:
            return jsonify({"error": "Complaint not found."}), 404

        actor = session.query(User).filter(User.id == uid).first()
        if role == "officer" and actor.department_id and complaint.department_id != actor.department_id:
            return jsonify({"error": "Forbidden: officers can only manage complaints in their own department."}), 403

        if complaint.status == new_status:
            return jsonify({"error": f"Complaint is already in '{new_status}' status."}), 400

        allowed_next = VALID_TRANSITIONS.get(complaint.status, set())
        if new_status not in allowed_next:
            return jsonify(
                {
                    "error": f"Invalid workflow transition from '{complaint.status}' to '{new_status}'.",
                    "allowed_next_statuses": sorted(list(allowed_next)),
                }
            ), 400

        res_digest = ""
        if saved_uploads:
            first_up = saved_uploads[0]
            res_digest = (
                f"ipfs:{first_up['ipfs_cid']}"
                if first_up["ipfs_cid"]
                else f"sha256:{first_up['sha256_hash']}"
            )
        remark_digest = compute_text_digest(remarks)

        try:
            receipt = bc_service.update_status(
                on_chain_id=complaint.on_chain_id,
                new_status=new_status,
                remark_digest=remark_digest,
                resolution_evidence_digest=res_digest,
            )
        except BlockchainUnavailableError as exc:
            for s in saved_uploads:
                (upload_dir / s["stored_filename"]).unlink(missing_ok=True)
            return jsonify({"error": str(exc), "code": "BLOCKCHAIN_UNAVAILABLE"}), 503

        old_status = complaint.status
        complaint.status = new_status
        if new_status == "resolved":
            complaint.resolved_at = datetime.now(timezone.utc).replace(tzinfo=None)
        if new_status == "escalated":
            complaint.escalated = True
            complaint.escalation_reason = remarks[:255]
        if assigned_officer_id:
            complaint.assigned_officer_id = int(assigned_officer_id)
        elif role == "officer" and not complaint.assigned_officer_id:
            complaint.assigned_officer_id = uid

        for s in saved_uploads:
            session.add(
                ComplaintEvidence(
                    complaint_id=complaint.id,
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

        session.add(
            ComplaintStatusHistory(
                complaint_id=complaint.id,
                actor_id=uid,
                old_status=old_status,
                new_status=new_status,
                remarks=remarks,
                remark_digest=remark_digest,
                on_chain_tx_hash=receipt["tx_hash"],
                block_number=receipt["block_number"],
            )
        )

        session.add(
            BlockchainTransaction(
                complaint_id=complaint.id,
                tx_type="STATUS_UPDATE",
                tx_hash=receipt["tx_hash"],
                block_number=receipt["block_number"],
                gas_used=receipt["gas_used"],
                contract_address=receipt["contract_address"],
                chain_id=receipt["chain_id"],
                status="confirmed",
                payload_hash=remark_digest,
            )
        )

        if complaint.citizen:
            _notify_user(
                session,
                complaint.citizen,
                complaint.id,
                f"Status Updated ({complaint.tracking_code}): {new_status.replace('_', ' ').title()}",
                f"Remarks: {remarks} (On-chain Tx: {receipt['tx_hash'][:18]}...)",
            )

        record_audit_log(
            session,
            actor_id=uid,
            actor_role=role,
            action="COMPLAINT_STATUS_UPDATED",
            resource_type="complaint",
            resource_id=complaint.tracking_code,
            details={"old_status": old_status, "new_status": new_status, "tx_hash": receipt["tx_hash"]},
        )

        session.flush()
        session.refresh(complaint)
        return jsonify({"complaint": complaint.to_dict(include_details=True), "blockchain_receipt": receipt})


@complaints_bp.post("/<int:complaint_id>/escalate")
@jwt_required()
def escalate_complaint(complaint_id: int):
    uid = current_user_id()
    role = get_jwt().get("role")
    raw = request.get_json(silent=True) or {}
    payload, err = validate_payload(EscalateSchema, raw)
    if err:
        return jsonify(err), 400

    reason = sanitize_text(payload["reason"], 255)
    bc_service = current_app.extensions["blockchain_service"]

    with session_scope() as session:
        complaint = session.query(Complaint).filter(Complaint.id == complaint_id).first()
        if not complaint:
            return jsonify({"error": "Complaint not found."}), 404

        if role not in ("admin", "auditor"):
            if complaint.citizen_id != uid:
                return jsonify({"error": "Forbidden: only admins, auditors, or the filing citizen may escalate."}), 403
            now = datetime.now(timezone.utc).replace(tzinfo=None)
            if complaint.sla_deadline and now < complaint.sla_deadline:
                return jsonify({"error": "Citizens can escalate only after the SLA deadline has passed."}), 400

        if complaint.escalated:
            return jsonify({"error": "Complaint is already escalated."}), 409

        reason_digest = compute_text_digest(reason)
        try:
            receipt = bc_service.escalate_complaint(complaint.on_chain_id, reason_digest)
        except BlockchainUnavailableError as exc:
            return jsonify({"error": str(exc), "code": "BLOCKCHAIN_UNAVAILABLE"}), 503

        old_status = complaint.status
        complaint.escalated = True
        complaint.escalation_reason = reason
        complaint.status = "escalated"

        session.add(
            ComplaintStatusHistory(
                complaint_id=complaint.id,
                actor_id=uid,
                old_status=old_status,
                new_status="escalated",
                remarks=reason,
                remark_digest=reason_digest,
                on_chain_tx_hash=receipt["tx_hash"],
                block_number=receipt["block_number"],
            )
        )
        session.add(
            BlockchainTransaction(
                complaint_id=complaint.id,
                tx_type="ESCALATE_COMPLAINT",
                tx_hash=receipt["tx_hash"],
                block_number=receipt["block_number"],
                gas_used=receipt["gas_used"],
                contract_address=receipt["contract_address"],
                chain_id=receipt["chain_id"],
                status="confirmed",
                payload_hash=reason_digest,
            )
        )
        record_audit_log(
            session,
            actor_id=uid,
            actor_role=role,
            action="COMPLAINT_ESCALATED",
            resource_type="complaint",
            resource_id=complaint.tracking_code,
            details={"reason": reason, "tx_hash": receipt["tx_hash"]},
        )

        session.flush()
        session.refresh(complaint)
        return jsonify({"complaint": complaint.to_dict(include_details=True), "blockchain_receipt": receipt})


@complaints_bp.post("/<int:complaint_id>/verify")
def verify_complaint_integrity(complaint_id: int):
    bc_service = current_app.extensions["blockchain_service"]
    with session_scope() as session:
        complaint = session.query(Complaint).filter(Complaint.id == complaint_id).first()
        if not complaint:
            return jsonify({"error": "Complaint not found."}), 404

        if complaint.blockchain_status != "CONFIRMED" or not complaint.on_chain_id:
            return jsonify(
                {
                    "tracking_code": complaint.tracking_code,
                    "blockchain_status": complaint.blockchain_status,
                    "blockchain_error": complaint.blockchain_error,
                    "db_tampered": False,
                    "proof": {"verified": False},
                    "error": f"Complaint blockchain status is '{complaint.blockchain_status}'. Retry outbox registration before verification.",
                }
            ), 400

        recomputed_hash = compute_complaint_keccak_hash(
            tracking_code=complaint.tracking_code,
            title=complaint.title,
            description=complaint.description,
            category=complaint.category,
            city=complaint.city,
            ward_number=complaint.ward_number or "",
            citizen_id=complaint.citizen_id,
            schema_version=complaint.hash_schema_version or "clg-hash-v1",
        )

        try:
            proof = bc_service.verify_complaint(complaint.on_chain_id, recomputed_hash)
        except Exception as exc:
            return jsonify({"error": str(exc)}), 503

        return jsonify(
            {
                "tracking_code": complaint.tracking_code,
                "hash_schema_version": complaint.hash_schema_version,
                "blockchain_status": complaint.blockchain_status,
                "recomputed_hash": recomputed_hash,
                "stored_db_hash": complaint.complaint_hash,
                "db_tampered": recomputed_hash != proof["on_chain_hash"],
                "proof": proof,
            }
        )


@complaints_bp.get("/evidence/<int:evidence_id>/download")
def download_evidence(evidence_id: int):
    verify_jwt_in_request(optional=True)
    claims = get_jwt() or {}
    uid = claims.get("sub")
    role = claims.get("role")

    with session_scope() as session:
        ev = session.query(ComplaintEvidence).filter(ComplaintEvidence.id == evidence_id).first()
        if not ev:
            return jsonify({"error": "Evidence file not found."}), 404
        complaint = ev.complaint
        if complaint and not complaint.is_public:
            if not uid or (int(uid) != complaint.citizen_id and role not in ("admin", "officer", "auditor")):
                return jsonify({"error": "Forbidden: private complaint evidence."}), 403
        stored_filename = ev.stored_filename
        original_filename = ev.original_filename
        sha256_hash = ev.sha256_hash
        ipfs_cid = ev.ipfs_cid

    upload_dir = Path(current_app.config["UPLOAD_DIR"]).resolve()
    local_file = upload_dir / stored_filename
    if not local_file.exists():
        if ipfs_cid:
            gateway = current_app.extensions["ipfs_service"].gateway_url
            return redirect(f"{gateway}/{ipfs_cid}", code=302)
        return jsonify({"error": "Evidence file unavailable on server storage."}), 404

    resp = send_from_directory(
        upload_dir,
        stored_filename,
        as_attachment=False,
        download_name=original_filename,
    )
    resp.headers["X-Content-Type-Options"] = "nosniff"
    resp.headers["X-Evidence-SHA256"] = sha256_hash
    return resp
