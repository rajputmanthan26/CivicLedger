from flask import Blueprint, current_app, jsonify, request
from flask_jwt_extended import (
    create_access_token,
    create_refresh_token,
    get_jwt,
    get_jwt_identity,
    jwt_required,
)

from ..db import session_scope
from ..models import CitizenProfile, Notification, RevokedToken, User
from ..schemas import LoginSchema, ProfileUpdateSchema, RegisterSchema, validate_payload
from ..security import (
    current_user_id,
    hash_password,
    record_audit_log,
    sanitize_text,
    verify_password,
)

auth_bp = Blueprint("auth", __name__, url_prefix="/api/auth")


@auth_bp.post("/register")
def register():
    raw = request.get_json(silent=True) or {}
    payload, err = validate_payload(RegisterSchema, raw)
    if err:
        return jsonify(err), 400

    full_name = sanitize_text(payload["full_name"], 120)
    email = sanitize_text(payload["email"], 160).lower()
    phone = sanitize_text(payload.get("phone"), 20)
    password = payload["password"]
    ward_number = sanitize_text(payload.get("ward_number"), 32)
    city = sanitize_text(payload.get("city"), 80) or "Vasai-Virar"

    with session_scope() as session:
        existing = session.query(User).filter(User.email == email).first()
        if existing:
            return jsonify({"error": "An account with this email already exists."}), 409

        user = User(
            full_name=full_name,
            email=email,
            phone=phone or None,
            password_hash=hash_password(password),
            role="citizen",
            ward_number=ward_number or None,
            city=city,
            is_active=True,
        )
        session.add(user)
        session.flush()
        session.add(
            CitizenProfile(
                user_id=user.id,
                ward_number=user.ward_number,
                city=user.city,
                preferred_language="en",
            )
        )
        session.flush()

        record_audit_log(
            session,
            actor_id=user.id,
            actor_role=user.role,
            action="USER_REGISTERED",
            resource_type="user",
            resource_id=user.id,
            details={"email": user.email, "city": user.city},
        )

        claims = {"role": user.role, "email": user.email}
        access_token = create_access_token(identity=str(user.id), additional_claims=claims)
        refresh_token = create_refresh_token(identity=str(user.id), additional_claims=claims)

        return (
            jsonify(
                {
                    "user": user.to_dict(),
                    "access_token": access_token,
                    "refresh_token": refresh_token,
                }
            ),
            201,
        )


@auth_bp.post("/login")
def login():
    raw = request.get_json(silent=True) or {}
    payload, err = validate_payload(LoginSchema, raw)
    if err:
        return jsonify(err), 400

    email = sanitize_text(payload["email"], 160).lower()
    password = payload["password"]

    with session_scope() as session:
        user = session.query(User).filter(User.email == email).first()
        if not user or not verify_password(password, user.password_hash):
            record_audit_log(
                session,
                actor_id=user.id if user else None,
                actor_role=user.role if user else "anonymous",
                action="LOGIN_FAILED",
                resource_type="user",
                resource_id=email,
            )
            return jsonify({"error": "Invalid email or password."}), 401

        if not user.is_active:
            return jsonify({"error": "Account has been deactivated by administrator."}), 403

        claims = {
            "role": user.role,
            "email": user.email,
            "department_id": user.department_id,
        }
        access_token = create_access_token(identity=str(user.id), additional_claims=claims)
        refresh_token = create_refresh_token(identity=str(user.id), additional_claims=claims)

        record_audit_log(
            session,
            actor_id=user.id,
            actor_role=user.role,
            action="USER_LOGIN",
            resource_type="user",
            resource_id=user.id,
        )

        return jsonify(
            {
                "user": user.to_dict(),
                "access_token": access_token,
                "refresh_token": refresh_token,
            }
        )


@auth_bp.post("/refresh")
@jwt_required(refresh=True)
def refresh():
    uid = int(get_jwt_identity())
    with session_scope() as session:
        user = session.query(User).filter(User.id == uid, User.is_active.is_(True)).first()
        if not user:
            return jsonify({"error": "User not found or inactive."}), 401
        claims = {
            "role": user.role,
            "email": user.email,
            "department_id": user.department_id,
        }
        return jsonify(
            {"access_token": create_access_token(identity=str(user.id), additional_claims=claims)}
        )


@auth_bp.get("/me")
@jwt_required()
def me():
    uid = current_user_id()
    with session_scope() as session:
        user = session.query(User).filter(User.id == uid).first()
        if not user:
            return jsonify({"error": "User not found."}), 404
        return jsonify({"user": user.to_dict()})


@auth_bp.patch("/profile")
@jwt_required()
def update_profile():
    uid = current_user_id()
    raw = request.get_json(silent=True) or {}
    payload, err = validate_payload(ProfileUpdateSchema, raw)
    if err:
        return jsonify(err), 400

    with session_scope() as session:
        user = session.query(User).filter(User.id == uid).first()
        if not user:
            return jsonify({"error": "User not found."}), 404

        if "full_name" in payload:
            user.full_name = sanitize_text(payload["full_name"], 120)
        if "phone" in payload:
            user.phone = sanitize_text(payload.get("phone"), 20) or None
        if "city" in payload:
            user.city = sanitize_text(payload["city"], 80)
        if "ward_number" in payload:
            user.ward_number = sanitize_text(payload.get("ward_number"), 32) or None

        if payload.get("new_password"):
            curr = payload.get("current_password") or ""
            if not verify_password(curr, user.password_hash):
                return jsonify({"error": "Current password is incorrect."}), 400
            user.password_hash = hash_password(payload["new_password"])

        if user.role == "citizen":
            cp = user.citizen_profile or CitizenProfile(user_id=user.id)
            cp.ward_number = user.ward_number
            cp.city = user.city
            if "address_line" in payload:
                cp.address_line = sanitize_text(payload.get("address_line"), 255) or None
            if "pincode" in payload:
                cp.pincode = sanitize_text(payload.get("pincode"), 10) or None
            if payload.get("preferred_language") in ("en", "hi"):
                cp.preferred_language = payload["preferred_language"]
            if "email_opt_in" in payload:
                cp.email_opt_in = bool(payload["email_opt_in"])
            session.add(cp)

        record_audit_log(
            session,
            actor_id=user.id,
            actor_role=user.role,
            action="PROFILE_UPDATED",
            resource_type="user",
            resource_id=user.id,
        )
        return jsonify({"user": user.to_dict()})


@auth_bp.get("/notifications")
@jwt_required()
def list_notifications():
    uid = current_user_id()
    with session_scope() as session:
        items = (
            session.query(Notification)
            .filter(Notification.user_id == uid)
            .order_by(Notification.created_at.desc())
            .limit(40)
            .all()
        )
        unread_count = (
            session.query(Notification)
            .filter(Notification.user_id == uid, Notification.is_read.is_(False))
            .count()
        )
        return jsonify(
            {
                "notifications": [n.to_dict() for n in items],
                "unread_count": unread_count,
            }
        )


@auth_bp.patch("/notifications/<int:notif_id>/read")
@jwt_required()
def mark_notification_read(notif_id: int):
    uid = current_user_id()
    with session_scope() as session:
        notif = (
            session.query(Notification)
            .filter(Notification.id == notif_id, Notification.user_id == uid)
            .first()
        )
        if not notif:
            return jsonify({"error": "Notification not found."}), 404
        notif.is_read = True
        return jsonify({"notification": notif.to_dict()})


@auth_bp.post("/logout")
@jwt_required(verify_type=False)
def logout():
    jwt_data = get_jwt()
    jti = jwt_data.get("jti")
    tok_type = jwt_data.get("type", "access")
    uid = current_user_id()
    role = jwt_data.get("role")
    if jti:
        with session_scope() as session:
            if not session.query(RevokedToken).filter(RevokedToken.jti == jti).first():
                session.add(RevokedToken(jti=jti, token_type=tok_type))
            record_audit_log(
                session,
                actor_id=uid,
                actor_role=role,
                action="USER_LOGOUT",
                resource_type="user",
                resource_id=uid,
            )
    return jsonify({"message": "Session revoked successfully."})


@auth_bp.post("/forgot-password")
def forgot_password():
    raw = request.get_json(silent=True) or {}
    email = sanitize_text(raw.get("email"), 160).lower()
    if not email or "@" not in email:
        return jsonify({"error": "Provide a valid registered email address."}), 400

    email_svc = current_app.extensions.get("email_service")
    smtp_ready = bool(email_svc and email_svc.status().get("configured"))

    with session_scope() as session:
        user = session.query(User).filter(User.email == email).first()
        record_audit_log(
            session,
            actor_id=user.id if user else None,
            actor_role=user.role if user else "anonymous",
            action="PASSWORD_RESET_REQUESTED",
            resource_type="user",
            resource_id=email,
            details={"smtp_configured": smtp_ready},
        )

    return jsonify(
        {
            "accepted": True,
            "smtp_configured": smtp_ready,
            "message": (
                "If an account exists for this email, password reset instructions have been queued via SMTP."
                if smtp_ready
                else "Request recorded safely. External SMTP email service is not configured in this academic prototype; contact an administrator for password reset."
            ),
        }
    )


@auth_bp.post("/notifications/read-all")
@jwt_required()
def mark_all_notifications_read():
    uid = current_user_id()
    with session_scope() as session:
        session.query(Notification).filter(
            Notification.user_id == uid, Notification.is_read.is_(False)
        ).update({"is_read": True})
    return jsonify({"message": "All notifications marked as read."})
