from datetime import datetime, timezone
from flask import Blueprint, current_app, jsonify, request
from flask_jwt_extended import get_jwt

from ..db import session_scope
from ..models import (
    AuditLog,
    BlockchainTransaction,
    CitizenProfile,
    Complaint,
    ComplaintAssignment,
    ComplaintCategory,
    ComplaintStatusHistory,
    Department,
    EscalationHistory,
    Notification,
    OfficerProfile,
    SystemSetting,
    User,
)
from ..services.escalation_worker import run_escalation_and_sla_pass
from ..schemas import (
    AdminAssignSchema,
    AdminCreateUserSchema,
    CategoryCreateSchema,
    DepartmentCreateSchema,
    DepartmentUpdateSchema,
    SystemSettingsUpdateSchema,
    UserUpdateSchema,
    validate_payload,
)
from ..security import (
    compute_text_digest,
    current_user_id,
    hash_password,
    record_audit_log,
    role_required,
    sanitize_text,
)
from ..services.blockchain_service import BlockchainUnavailableError

admin_bp = Blueprint("admin", __name__, url_prefix="/api/admin")


@admin_bp.get("/departments")
@role_required("admin", "auditor", "officer")
def list_departments():
    with session_scope() as session:
        depts = session.query(Department).order_by(Department.name.asc()).all()
        return jsonify({"departments": [d.to_dict() for d in depts]})


@admin_bp.post("/departments")
@role_required("admin")
def create_department():
    uid = current_user_id()
    role = get_jwt().get("role")
    raw = request.get_json(silent=True) or {}
    payload, err = validate_payload(DepartmentCreateSchema, raw)
    if err:
        return jsonify(err), 400

    code = sanitize_text(payload["code"], 32).upper()
    name = sanitize_text(payload["name"], 120)
    description = sanitize_text(payload.get("description"), 500)
    default_sla_hours = int(payload.get("default_sla_hours") or 72)
    contact_email = sanitize_text(payload.get("contact_email"), 160)

    with session_scope() as session:
        exists = (
            session.query(Department)
            .filter((Department.code == code) | (Department.name == name))
            .first()
        )
        if exists:
            return jsonify({"error": "Department with this code or name already exists."}), 409

        dept = Department(
            code=code,
            name=name,
            description=description,
            default_sla_hours=default_sla_hours,
            contact_email=contact_email or None,
        )
        session.add(dept)
        session.flush()
        record_audit_log(
            session,
            actor_id=uid,
            actor_role=role,
            action="DEPARTMENT_CREATED",
            resource_type="department",
            resource_id=dept.code,
        )
        return jsonify({"department": dept.to_dict()}), 201


@admin_bp.patch("/departments/<int:dept_id>")
@role_required("admin")
def update_department(dept_id: int):
    uid = current_user_id()
    role = get_jwt().get("role")
    raw = request.get_json(silent=True) or {}
    payload, err = validate_payload(DepartmentUpdateSchema, raw)
    if err:
        return jsonify(err), 400

    with session_scope() as session:
        dept = session.query(Department).filter(Department.id == dept_id).first()
        if not dept:
            return jsonify({"error": "Department not found."}), 404
        if "name" in payload:
            dept.name = sanitize_text(payload["name"], 120)
        if "description" in payload:
            dept.description = sanitize_text(payload["description"], 500)
        if "default_sla_hours" in payload:
            dept.default_sla_hours = int(payload["default_sla_hours"])
        if "contact_email" in payload:
            dept.contact_email = sanitize_text(payload.get("contact_email"), 160) or None
        if "is_active" in payload:
            dept.is_active = bool(payload["is_active"])

        record_audit_log(
            session,
            actor_id=uid,
            actor_role=role,
            action="DEPARTMENT_UPDATED",
            resource_type="department",
            resource_id=dept.code,
        )
        return jsonify({"department": dept.to_dict()})


@admin_bp.get("/categories")
@role_required("admin", "auditor")
def list_categories():
    with session_scope() as session:
        cats = session.query(ComplaintCategory).order_by(ComplaintCategory.id.asc()).all()
        return jsonify({"categories": [c.to_dict() for c in cats]})


@admin_bp.post("/categories")
@role_required("admin")
def create_category():
    uid = current_user_id()
    role = get_jwt().get("role")
    raw = request.get_json(silent=True) or {}
    payload, err = validate_payload(CategoryCreateSchema, raw)
    if err:
        return jsonify(err), 400

    name = sanitize_text(payload["name"], 100)
    with session_scope() as session:
        if session.query(ComplaintCategory).filter(ComplaintCategory.name == name).first():
            return jsonify({"error": "Category already exists."}), 409
        cat = ComplaintCategory(
            name=name,
            description=sanitize_text(payload.get("description"), 255),
            default_department_id=payload.get("default_department_id"),
            default_sla_hours=int(payload.get("default_sla_hours") or 48),
        )
        session.add(cat)
        session.flush()
        record_audit_log(
            session,
            actor_id=uid,
            actor_role=role,
            action="CATEGORY_CREATED",
            resource_type="category",
            resource_id=cat.name,
        )
        return jsonify({"category": cat.to_dict()}), 201


@admin_bp.patch("/categories/<int:cat_id>")
@role_required("admin")
def toggle_category(cat_id: int):
    uid = current_user_id()
    role = get_jwt().get("role")
    raw = request.get_json(silent=True) or {}
    with session_scope() as session:
        cat = session.query(ComplaintCategory).filter(ComplaintCategory.id == cat_id).first()
        if not cat:
            return jsonify({"error": "Category not found."}), 404
        if "is_active" in raw:
            cat.is_active = bool(raw["is_active"])
        if "default_sla_hours" in raw:
            cat.default_sla_hours = max(6, int(raw["default_sla_hours"]))
        if "default_department_id" in raw:
            cat.default_department_id = int(raw["default_department_id"]) if raw["default_department_id"] else None

        record_audit_log(
            session,
            actor_id=uid,
            actor_role=role,
            action="CATEGORY_UPDATED",
            resource_type="category",
            resource_id=cat.name,
        )
        return jsonify({"category": cat.to_dict()})


@admin_bp.get("/users")
@role_required("admin", "auditor")
def list_users():
    role_filter = sanitize_text(request.args.get("role"), 24).lower()
    with session_scope() as session:
        q = session.query(User)
        if role_filter in ("citizen", "officer", "auditor", "admin"):
            q = q.filter(User.role == role_filter)
        users = q.order_by(User.created_at.desc()).all()
        return jsonify({"users": [u.to_dict() for u in users]})


def create_user_record(raw: dict, actor_uid: int | None, actor_role: str | None):
    payload, err = validate_payload(AdminCreateUserSchema, raw)
    if err:
        return jsonify(err), 400

    email = sanitize_text(payload["email"], 160).lower()
    with session_scope() as session:
        if session.query(User).filter(User.email == email).first():
            return jsonify({"error": "User with this email already exists."}), 409

        user = User(
            full_name=sanitize_text(payload["full_name"], 120),
            email=email,
            phone=sanitize_text(payload.get("phone"), 20) or None,
            password_hash=hash_password(payload["password"]),
            role=payload["role"],
            department_id=payload.get("department_id"),
            city=sanitize_text(payload.get("city"), 80) or "Mumbai",
            ward_number=sanitize_text(payload.get("ward_number"), 32) or None,
            is_active=True,
        )
        session.add(user)
        session.flush()
        if user.role == "citizen":
            session.add(CitizenProfile(user_id=user.id, ward_number=user.ward_number, city=user.city))
        elif user.role == "officer":
            session.add(
                OfficerProfile(
                    user_id=user.id,
                    employee_code=f"CLG-OFF-{user.id:05d}",
                    designation="Municipal Field Officer",
                    department_id=user.department_id,
                )
            )
        session.flush()
        record_audit_log(
            session,
            actor_id=actor_uid,
            actor_role=actor_role,
            action="USER_CREATED_BY_ADMIN",
            resource_type="user",
            resource_id=user.id,
            details={"email": user.email, "role": user.role, "department_id": user.department_id},
        )
        return jsonify({"user": user.to_dict()}), 201


@admin_bp.post("/users")
@role_required("admin")
def create_user():
    uid = current_user_id()
    actor_role = get_jwt().get("role")
    raw = request.get_json(silent=True) or {}
    return create_user_record(raw, uid, actor_role)


@admin_bp.patch("/users/<int:user_id>")
@role_required("admin")
def update_user(user_id: int):
    uid = current_user_id()
    actor_role = get_jwt().get("role")
    raw = request.get_json(silent=True) or {}
    payload, err = validate_payload(UserUpdateSchema, raw)
    if err:
        return jsonify(err), 400

    with session_scope() as session:
        target = session.query(User).filter(User.id == user_id).first()
        if not target:
            return jsonify({"error": "User not found."}), 404

        if "role" in payload:
            target.role = payload["role"]

        if "department_id" in payload:
            dept_id = payload.get("department_id")
            target.department_id = int(dept_id) if dept_id else None

        if "is_active" in payload:
            if target.id == uid and not bool(payload["is_active"]):
                return jsonify({"error": "Administrators cannot deactivate themselves."}), 400
            target.is_active = bool(payload["is_active"])

        record_audit_log(
            session,
            actor_id=uid,
            actor_role=actor_role,
            action="USER_UPDATED",
            resource_type="user",
            resource_id=target.id,
            details={"role": target.role, "department_id": target.department_id, "is_active": target.is_active},
        )
        return jsonify({"user": target.to_dict()})


@admin_bp.post("/complaints/<int:complaint_id>/assign")
@role_required("admin")
def assign_complaint(complaint_id: int):
    uid = current_user_id()
    role = get_jwt().get("role")
    raw = request.get_json(silent=True) or {}
    payload, err = validate_payload(AdminAssignSchema, raw)
    if err:
        return jsonify(err), 400

    bc_service = current_app.extensions["blockchain_service"]
    remarks = sanitize_text(payload.get("remarks"), 500)

    with session_scope() as session:
        complaint = session.query(Complaint).filter(Complaint.id == complaint_id).first()
        if not complaint:
            return jsonify({"error": "Complaint not found."}), 404

        dept = session.query(Department).filter(Department.id == payload["department_id"]).first()
        if not dept:
            return jsonify({"error": "Department not found."}), 404

        officer = None
        if payload.get("officer_id"):
            officer = session.query(User).filter(User.id == payload["officer_id"], User.role == "officer").first()
            if not officer:
                return jsonify({"error": "Assigned officer not found."}), 404

        complaint.department_id = dept.id
        complaint.assigned_officer_id = officer.id if officer else None
        complaint.assignment_status = "pending" if officer else "unassigned"
        session.add(
            ComplaintAssignment(
                complaint_id=complaint.id,
                department_id=dept.id,
                officer_id=officer.id if officer else None,
                assigned_by_id=uid,
                status="pending" if officer else "reassigned",
                remarks=remarks,
            )
        )

        digest = compute_text_digest(remarks)
        tx_hash = None
        block_num = None
        if complaint.status != "assigned":
            try:
                receipt = bc_service.update_status(complaint.on_chain_id, "assigned", digest, "")
                tx_hash = receipt["tx_hash"]
                block_num = receipt["block_number"]
                session.add(
                    BlockchainTransaction(
                        complaint_id=complaint.id,
                        tx_type="ADMIN_ASSIGN",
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
        complaint.status = "assigned"
        session.add(
            ComplaintStatusHistory(
                complaint_id=complaint.id,
                actor_id=uid,
                old_status=old_st,
                new_status="assigned",
                remarks=f"{remarks} (Dept: {dept.name}" + (f", Officer: {officer.full_name})" if officer else ")"),
                remark_digest=digest,
                on_chain_tx_hash=tx_hash,
                block_number=block_num,
            )
        )
        if officer:
            session.add(
                Notification(
                    user_id=officer.id,
                    complaint_id=complaint.id,
                    channel="in_app",
                    subject=f"Assigned by Admin: {complaint.tracking_code}",
                    message=f"You have been assigned '{complaint.title}'. Accept or reject in Officer Desk.",
                )
            )
        record_audit_log(
            session,
            actor_id=uid,
            actor_role=role,
            action="COMPLAINT_ASSIGNED_BY_ADMIN",
            resource_type="complaint",
            resource_id=complaint.tracking_code,
            details={"department_id": dept.id, "officer_id": officer.id if officer else None},
        )
        session.flush()
        session.refresh(complaint)
        return jsonify({"complaint": complaint.to_dict(include_details=True)})


@admin_bp.get("/settings")
@role_required("admin", "auditor")
def get_settings():
    with session_scope() as session:
        rows = session.query(SystemSetting).order_by(SystemSetting.setting_key.asc()).all()
        return jsonify({"settings": [r.to_dict() for r in rows]})


@admin_bp.patch("/settings")
@role_required("admin")
def update_settings():
    uid = current_user_id()
    role = get_jwt().get("role")
    raw = request.get_json(silent=True) or {}
    payload, err = validate_payload(SystemSettingsUpdateSchema, raw)
    if err:
        return jsonify(err), 400

    with session_scope() as session:
        for key, val in payload["settings"].items():
            clean_key = sanitize_text(key, 80)
            clean_val = sanitize_text(val, 500)
            row = session.query(SystemSetting).filter(SystemSetting.setting_key == clean_key).first()
            if row:
                row.setting_value = clean_val
            else:
                session.add(SystemSetting(setting_key=clean_key, setting_value=clean_val))
        record_audit_log(
            session,
            actor_id=uid,
            actor_role=role,
            action="SYSTEM_SETTINGS_UPDATED",
            resource_type="settings",
            details=payload["settings"],
        )
        rows = session.query(SystemSetting).order_by(SystemSetting.setting_key.asc()).all()
        return jsonify({"settings": [r.to_dict() for r in rows]})


@admin_bp.get("/audit-logs")
@role_required("admin", "auditor")
def list_audit_logs():
    limit = min(100, request.args.get("limit", default=50, type=int))
    with session_scope() as session:
        logs = (
            session.query(AuditLog)
            .order_by(AuditLog.created_at.desc())
            .limit(limit)
            .all()
        )
        return jsonify({"audit_logs": [l.to_dict() for l in logs]})


@admin_bp.get("/escalations")
@role_required("admin", "auditor", "officer")
def list_escalations():
    with session_scope() as session:
        rows = (
            session.query(EscalationHistory)
            .order_by(EscalationHistory.created_at.desc())
            .limit(100)
            .all()
        )
        return jsonify({"escalations": [r.to_dict() for r in rows]})


@admin_bp.post("/sla-sweep")
@role_required("admin", "auditor")
def run_sla_sweep():
    """Idempotent multi-level SLA deadline & escalation sweep."""
    uid = current_user_id()
    role = get_jwt().get("role")
    res = run_escalation_and_sla_pass(current_app._get_current_object(), triggered_by="admin_manual", actor_id=uid)
    with session_scope() as session:
        record_audit_log(
            session,
            actor_id=uid,
            actor_role=role,
            action="SLA_SWEEP_EXECUTED",
            resource_type="system",
            details=res,
        )
    return jsonify({"escalated_count": res["escalated_count"], "tracking_codes": res["escalated_codes"], "warned_count": res["warned_count"]})
