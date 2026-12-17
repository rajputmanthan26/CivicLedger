from flask import Blueprint, current_app, jsonify, request
from flask_jwt_extended import get_jwt

from ..db import session_scope
from ..models import Complaint, Department
from ..schemas import AIAnalyzeSchema, validate_payload
from ..security import current_user_id, record_audit_log, role_required, sanitize_text

ai_bp = Blueprint("ai", __name__, url_prefix="/api/ai")


@ai_bp.post("/analyze")
def analyze_grievance():
    """Real-time NLP + optional LLM classification, geo+text duplicate detection, and summary."""
    raw = request.get_json(silent=True) or {}
    payload, err = validate_payload(AIAnalyzeSchema, raw)
    if err:
        return jsonify(err), 400

    title = sanitize_text(payload.get("title"), 200)
    description = sanitize_text(payload.get("description"), 4000)
    location_address = sanitize_text(payload.get("location_address"), 255)
    latitude = payload.get("latitude")
    longitude = payload.get("longitude")

    if len(f"{title} {description}".strip()) < 10:
        return jsonify({"error": "Provide at least 10 characters of grievance details for AI analysis."}), 400

    ai_engine = current_app.extensions["ai_engine"]

    with session_scope() as session:
        open_complaints = (
            session.query(Complaint)
            .filter(
                Complaint.is_public.is_(True),
                Complaint.status.notin_(["resolved", "citizen_confirmation", "closed", "rejected"]),
            )
            .order_by(Complaint.created_at.desc())
            .limit(200)
            .all()
        )
        existing_payload = [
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
            for c in open_complaints
        ]

        result = ai_engine.predict(
            title=title,
            description=description,
            location_address=location_address,
            latitude=latitude,
            longitude=longitude,
            existing_complaints=existing_payload,
        )

        dept = (
            session.query(Department)
            .filter(Department.code == result["recommended_department_code"])
            .first()
        )
        result["recommended_department"] = dept.to_dict() if dept else None

    return jsonify(result)


@ai_bp.get("/metrics")
def get_ai_metrics():
    ai_engine = current_app.extensions["ai_engine"]
    return jsonify({**ai_engine.metrics, "provider_status": ai_engine.provider_status()})


@ai_bp.post("/retrain")
@role_required("admin")
def retrain_model():
    ai_engine = current_app.extensions["ai_engine"]
    uid = current_user_id()
    role = get_jwt().get("role")

    with session_scope() as session:
        verified_rows = (
            session.query(Complaint)
            .filter(Complaint.status.in_(["verified", "assigned", "in_progress", "resolved"]))
            .all()
        )
        extra_samples = [
            (f"{c.title} {c.description}", c.category, c.priority)
            for c in verified_rows
            if c.title and c.description and c.category and c.priority
        ]
        metrics = ai_engine.train(extra_samples=extra_samples)

        record_audit_log(
            session,
            actor_id=uid,
            actor_role=role,
            action="AI_MODEL_RETRAINED",
            resource_type="ai_model",
            resource_id=ai_engine.model_version,
            details=metrics,
        )

    return jsonify({"message": "AI model retrained successfully.", "metrics": metrics})
