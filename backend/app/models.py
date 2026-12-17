from datetime import datetime, timezone
from sqlalchemy import (
    Boolean,
    Column,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import relationship
from .db import db


def utcnow():
    return datetime.now(timezone.utc).replace(tzinfo=None)


class Department(db.Model):
    __tablename__ = "departments"

    id = Column(Integer, primary_key=True, autoincrement=True)
    code = Column(String(32), unique=True, nullable=False)
    name = Column(String(120), unique=True, nullable=False)
    description = Column(Text, nullable=True)
    default_sla_hours = Column(Integer, nullable=False, default=72)
    contact_email = Column(String(160), nullable=True)
    is_active = Column(Boolean, nullable=False, default=True)
    created_at = Column(DateTime, nullable=False, default=utcnow)

    officers = relationship("User", back_populates="department")
    complaints = relationship("Complaint", back_populates="department")

    def to_dict(self):
        return {
            "id": self.id,
            "code": self.code,
            "name": self.name,
            "description": self.description,
            "default_sla_hours": self.default_sla_hours,
            "contact_email": self.contact_email,
            "is_active": self.is_active,
            "created_at": self.created_at.isoformat() if self.created_at else None,
        }


class User(db.Model):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, autoincrement=True)
    full_name = Column(String(120), nullable=False)
    email = Column(String(160), unique=True, nullable=False, index=True)
    phone = Column(String(20), nullable=True)
    password_hash = Column(String(255), nullable=False)
    role = Column(String(24), nullable=False, default="citizen", index=True)
    department_id = Column(Integer, ForeignKey("departments.id", ondelete="SET NULL"), nullable=True)
    ward_number = Column(String(32), nullable=True)
    city = Column(String(80), nullable=True)
    is_active = Column(Boolean, nullable=False, default=True)
    created_at = Column(DateTime, nullable=False, default=utcnow)
    updated_at = Column(DateTime, nullable=False, default=utcnow, onupdate=utcnow)

    department = relationship("Department", back_populates="officers")
    citizen_profile = relationship("CitizenProfile", back_populates="user", uselist=False, cascade="all, delete-orphan")
    officer_profile = relationship("OfficerProfile", back_populates="user", uselist=False, cascade="all, delete-orphan")

    def to_dict(self):
        return {
            "id": self.id,
            "full_name": self.full_name,
            "email": self.email,
            "phone": self.phone,
            "role": self.role,
            "department_id": self.department_id,
            "department_name": self.department.name if self.department else None,
            "ward_number": self.ward_number,
            "city": self.city,
            "is_active": self.is_active,
            "citizen_profile": self.citizen_profile.to_dict() if self.citizen_profile else None,
            "officer_profile": self.officer_profile.to_dict() if self.officer_profile else None,
            "created_at": self.created_at.isoformat() if self.created_at else None,
        }


class CitizenProfile(db.Model):
    __tablename__ = "citizen_profiles"

    id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), unique=True, nullable=False)
    address_line = Column(String(255), nullable=True)
    ward_number = Column(String(32), nullable=True)
    city = Column(String(80), nullable=True)
    pincode = Column(String(10), nullable=True)
    preferred_language = Column(String(8), nullable=False, default="en")
    email_opt_in = Column(Boolean, nullable=False, default=False)
    created_at = Column(DateTime, nullable=False, default=utcnow)
    updated_at = Column(DateTime, nullable=False, default=utcnow, onupdate=utcnow)

    user = relationship("User", back_populates="citizen_profile")

    def to_dict(self):
        return {
            "id": self.id,
            "user_id": self.user_id,
            "address_line": self.address_line,
            "ward_number": self.ward_number,
            "city": self.city,
            "pincode": self.pincode,
            "preferred_language": self.preferred_language,
            "email_opt_in": self.email_opt_in,
            "updated_at": self.updated_at.isoformat() if self.updated_at else None,
        }


class OfficerProfile(db.Model):
    __tablename__ = "officer_profiles"

    id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), unique=True, nullable=False)
    employee_code = Column(String(40), unique=True, nullable=False)
    designation = Column(String(120), nullable=False, default="Field Grievance Officer")
    department_id = Column(Integer, ForeignKey("departments.id", ondelete="SET NULL"), nullable=True, index=True)
    max_active_cases = Column(Integer, nullable=False, default=25)
    created_at = Column(DateTime, nullable=False, default=utcnow)
    updated_at = Column(DateTime, nullable=False, default=utcnow, onupdate=utcnow)

    user = relationship("User", back_populates="officer_profile")
    department = relationship("Department")

    def to_dict(self):
        return {
            "id": self.id,
            "user_id": self.user_id,
            "employee_code": self.employee_code,
            "designation": self.designation,
            "department_id": self.department_id,
            "max_active_cases": self.max_active_cases,
            "updated_at": self.updated_at.isoformat() if self.updated_at else None,
        }


class Complaint(db.Model):
    __tablename__ = "complaints"

    id = Column(Integer, primary_key=True, autoincrement=True)
    tracking_code = Column(String(32), unique=True, nullable=False, index=True)
    citizen_id = Column(Integer, ForeignKey("users.id", ondelete="RESTRICT"), nullable=False)
    department_id = Column(Integer, ForeignKey("departments.id", ondelete="RESTRICT"), nullable=False)
    assigned_officer_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)

    title = Column(String(200), nullable=False)
    description = Column(Text, nullable=False)
    category = Column(String(80), nullable=False, index=True)
    ai_predicted_category = Column(String(80), nullable=True)
    ai_confidence = Column(Float, nullable=True)
    priority = Column(String(24), nullable=False, default="medium", index=True)
    ai_priority_score = Column(Float, nullable=True)
    status = Column(String(32), nullable=False, default="submitted", index=True)

    location_address = Column(String(255), nullable=False)
    ward_number = Column(String(32), nullable=True)
    city = Column(String(80), nullable=False)
    state = Column(String(80), nullable=False, default="Maharashtra")
    pincode = Column(String(10), nullable=True)
    latitude = Column(Float, nullable=True)
    longitude = Column(Float, nullable=True)
    share_exact_location = Column(Boolean, nullable=False, default=True)

    complaint_hash = Column(String(66), nullable=False)
    hash_schema_version = Column(String(24), nullable=False, default="clg-hash-v1")
    blockchain_status = Column(String(24), nullable=False, default="PENDING")
    blockchain_error = Column(Text, nullable=True)
    on_chain_id = Column(Integer, nullable=True)
    on_chain_tx_hash = Column(String(66), nullable=True)

    upvote_count = Column(Integer, nullable=False, default=0)
    is_public = Column(Boolean, nullable=False, default=True)
    sla_hours = Column(Integer, nullable=False, default=72)
    sla_deadline = Column(DateTime, nullable=False)
    escalated = Column(Boolean, nullable=False, default=False)
    escalation_level = Column(Integer, nullable=False, default=0)
    escalation_reason = Column(String(255), nullable=True)
    assignment_status = Column(String(24), nullable=False, default="pending")
    assignment_reason = Column(String(255), nullable=True)
    feedback_rating = Column(Integer, nullable=True)
    feedback_comment = Column(Text, nullable=True)
    feedback_submitted_at = Column(DateTime, nullable=True)
    reopen_count = Column(Integer, nullable=False, default=0)
    reopen_reason = Column(String(255), nullable=True)
    resolved_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, nullable=False, default=utcnow)
    updated_at = Column(DateTime, nullable=False, default=utcnow, onupdate=utcnow)

    citizen = relationship("User", foreign_keys=[citizen_id])
    assigned_officer = relationship("User", foreign_keys=[assigned_officer_id])
    department = relationship("Department", back_populates="complaints")
    history = relationship(
        "ComplaintStatusHistory",
        back_populates="complaint",
        order_by="ComplaintStatusHistory.created_at.asc()",
        cascade="all, delete-orphan",
    )
    evidences = relationship(
        "ComplaintEvidence",
        back_populates="complaint",
        order_by="ComplaintEvidence.created_at.asc()",
        cascade="all, delete-orphan",
    )
    blockchain_txs = relationship(
        "BlockchainTransaction",
        back_populates="complaint",
        order_by="BlockchainTransaction.created_at.asc()",
        cascade="all, delete-orphan",
    )
    ai_prediction = relationship(
        "AIPrediction",
        back_populates="complaint",
        uselist=False,
        cascade="all, delete-orphan",
    )
    outbox_entries = relationship(
        "BlockchainOutbox",
        back_populates="complaint",
        order_by="BlockchainOutbox.created_at.desc()",
        cascade="all, delete-orphan",
    )
    escalation_entries = relationship(
        "EscalationHistory",
        back_populates="complaint",
        order_by="EscalationHistory.level.asc()",
        cascade="all, delete-orphan",
    )
    assignments = relationship(
        "ComplaintAssignment",
        back_populates="complaint",
        order_by="ComplaintAssignment.created_at.desc()",
        cascade="all, delete-orphan",
    )
    feedback_record = relationship(
        "ComplaintFeedback",
        back_populates="complaint",
        uselist=False,
        cascade="all, delete-orphan",
    )

    def to_dict(self, include_details: bool = False, viewer_role: str | None = None, viewer_id: int | None = None):
        now = utcnow()
        sla_breached = (
            self.status not in ("resolved", "citizen_confirmation", "closed", "rejected")
            and self.sla_deadline is not None
            and now > self.sla_deadline
        )
        can_see_exact = (
            self.share_exact_location
            or (viewer_role in ("admin", "officer", "auditor"))
            or (viewer_id is not None and int(viewer_id) == self.citizen_id)
        )
        loc_display = (
            self.location_address
            if can_see_exact
            else f"{self.ward_number or 'Neighborhood Zone'}, {self.city} (Exact address hidden by citizen)"
        )
        lat_display = self.latitude if (can_see_exact or self.latitude is None) else round(self.latitude, 2)
        lng_display = self.longitude if (can_see_exact or self.longitude is None) else round(self.longitude, 2)

        data = {
            "id": self.id,
            "tracking_code": self.tracking_code,
            "citizen_id": self.citizen_id,
            "citizen_name": self.citizen.full_name if self.citizen else None,
            "department_id": self.department_id,
            "department_name": self.department.name if self.department else None,
            "department_code": self.department.code if self.department else None,
            "assigned_officer_id": self.assigned_officer_id,
            "assigned_officer_name": self.assigned_officer.full_name if self.assigned_officer else None,
            "title": self.title,
            "description": self.description,
            "category": self.category,
            "ai_predicted_category": self.ai_predicted_category,
            "ai_confidence": self.ai_confidence,
            "priority": self.priority,
            "ai_priority_score": self.ai_priority_score,
            "status": self.status,
            "location_address": loc_display,
            "ward_number": self.ward_number,
            "city": self.city,
            "state": self.state,
            "pincode": self.pincode,
            "latitude": lat_display,
            "longitude": lng_display,
            "share_exact_location": self.share_exact_location,
            "location_masked": not can_see_exact,
            "complaint_hash": self.complaint_hash,
            "hash_schema_version": self.hash_schema_version,
            "blockchain_status": self.blockchain_status,
            "blockchain_error": self.blockchain_error,
            "on_chain_id": self.on_chain_id,
            "on_chain_tx_hash": self.on_chain_tx_hash,
            "upvote_count": self.upvote_count,
            "is_public": self.is_public,
            "sla_hours": self.sla_hours,
            "sla_deadline": self.sla_deadline.isoformat() if self.sla_deadline else None,
            "sla_breached": sla_breached,
            "escalated": self.escalated,
            "escalation_level": self.escalation_level,
            "escalation_reason": self.escalation_reason,
            "assignment_status": self.assignment_status,
            "assignment_reason": self.assignment_reason,
            "feedback_rating": self.feedback_rating,
            "feedback_comment": self.feedback_comment,
            "feedback_submitted_at": self.feedback_submitted_at.isoformat() if self.feedback_submitted_at else None,
            "reopen_count": self.reopen_count,
            "reopen_reason": self.reopen_reason,
            "resolved_at": self.resolved_at.isoformat() if self.resolved_at else None,
            "qr_verify_path": f"/public/verify/{self.tracking_code}",
            "qr_image_url": f"/api/v1/public/qr/{self.tracking_code}.svg",
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "updated_at": self.updated_at.isoformat() if self.updated_at else None,
        }
        if include_details:
            data["history"] = [h.to_dict() for h in self.history]
            data["evidences"] = [e.to_dict() for e in self.evidences]
            data["blockchain_transactions"] = [t.to_dict() for t in self.blockchain_txs]
            data["ai_prediction"] = self.ai_prediction.to_dict() if self.ai_prediction else None
            data["escalation_history"] = [eh.to_dict() for eh in self.escalation_entries]
            data["outbox_entries"] = [ob.to_dict() for ob in self.outbox_entries]
            data["assignments"] = [a.to_dict() for a in self.assignments]
            data["feedback_record"] = self.feedback_record.to_dict() if self.feedback_record else None
        return data


class ComplaintStatusHistory(db.Model):
    __tablename__ = "complaint_status_history"

    id = Column(Integer, primary_key=True, autoincrement=True)
    complaint_id = Column(Integer, ForeignKey("complaints.id", ondelete="CASCADE"), nullable=False, index=True)
    actor_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    old_status = Column(String(32), nullable=True)
    new_status = Column(String(32), nullable=False)
    remarks = Column(Text, nullable=False)
    remark_digest = Column(String(80), nullable=False)
    on_chain_tx_hash = Column(String(66), nullable=True)
    block_number = Column(Integer, nullable=True)
    created_at = Column(DateTime, nullable=False, default=utcnow)

    complaint = relationship("Complaint", back_populates="history")
    actor = relationship("User")

    def to_dict(self):
        return {
            "id": self.id,
            "complaint_id": self.complaint_id,
            "actor_id": self.actor_id,
            "actor_name": self.actor.full_name if self.actor else "System",
            "actor_role": self.actor.role if self.actor else "system",
            "old_status": self.old_status,
            "new_status": self.new_status,
            "remarks": self.remarks,
            "remark_digest": self.remark_digest,
            "on_chain_tx_hash": self.on_chain_tx_hash,
            "block_number": self.block_number,
            "created_at": self.created_at.isoformat() if self.created_at else None,
        }


class ComplaintEvidence(db.Model):
    __tablename__ = "complaint_evidence"

    id = Column(Integer, primary_key=True, autoincrement=True)
    complaint_id = Column(Integer, ForeignKey("complaints.id", ondelete="CASCADE"), nullable=False, index=True)
    uploaded_by = Column(Integer, ForeignKey("users.id", ondelete="RESTRICT"), nullable=False)
    evidence_type = Column(String(24), nullable=False, default="submission")
    original_filename = Column(String(255), nullable=False)
    stored_filename = Column(String(255), unique=True, nullable=False)
    mime_type = Column(String(100), nullable=False)
    file_size_bytes = Column(Integer, nullable=False)
    sha256_hash = Column(String(64), nullable=False)
    ipfs_cid = Column(String(128), nullable=True)
    storage_mode = Column(String(32), nullable=False, default="local_sha256")
    created_at = Column(DateTime, nullable=False, default=utcnow)

    complaint = relationship("Complaint", back_populates="evidences")
    uploader = relationship("User")

    def to_dict(self):
        return {
            "id": self.id,
            "complaint_id": self.complaint_id,
            "uploaded_by": self.uploaded_by,
            "uploader_name": self.uploader.full_name if self.uploader else None,
            "evidence_type": self.evidence_type,
            "original_filename": self.original_filename,
            "mime_type": self.mime_type,
            "file_size_bytes": self.file_size_bytes,
            "sha256_hash": self.sha256_hash,
            "ipfs_cid": self.ipfs_cid,
            "storage_mode": self.storage_mode,
            "download_url": f"/api/complaints/evidence/{self.id}/download",
            "created_at": self.created_at.isoformat() if self.created_at else None,
        }


class ComplaintUpvote(db.Model):
    __tablename__ = "complaint_upvotes"
    __table_args__ = (UniqueConstraint("complaint_id", "user_id", name="uq_upvote_complaint_user"),)

    id = Column(Integer, primary_key=True, autoincrement=True)
    complaint_id = Column(Integer, ForeignKey("complaints.id", ondelete="CASCADE"), nullable=False)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    citizen_hash = Column(String(66), nullable=False)
    on_chain_tx_hash = Column(String(66), nullable=True)
    created_at = Column(DateTime, nullable=False, default=utcnow)


class BlockchainTransaction(db.Model):
    __tablename__ = "blockchain_records"

    id = Column(Integer, primary_key=True, autoincrement=True)
    complaint_id = Column(Integer, ForeignKey("complaints.id", ondelete="CASCADE"), nullable=False, index=True)
    tx_type = Column(String(48), nullable=False)
    tx_hash = Column(String(66), nullable=False, index=True)
    block_number = Column(Integer, nullable=False)
    gas_used = Column(Integer, nullable=False)
    contract_address = Column(String(42), nullable=False)
    chain_id = Column(Integer, nullable=False)
    status = Column(String(24), nullable=False, default="confirmed")
    payload_hash = Column(String(80), nullable=True)
    created_at = Column(DateTime, nullable=False, default=utcnow)

    complaint = relationship("Complaint", back_populates="blockchain_txs")

    def to_dict(self):
        return {
            "id": self.id,
            "complaint_id": self.complaint_id,
            "tx_type": self.tx_type,
            "tx_hash": self.tx_hash,
            "block_number": self.block_number,
            "gas_used": self.gas_used,
            "contract_address": self.contract_address,
            "chain_id": self.chain_id,
            "status": self.status,
            "payload_hash": self.payload_hash,
            "created_at": self.created_at.isoformat() if self.created_at else None,
        }


class AIPrediction(db.Model):
    __tablename__ = "ai_predictions"

    id = Column(Integer, primary_key=True, autoincrement=True)
    complaint_id = Column(Integer, ForeignKey("complaints.id", ondelete="CASCADE"), nullable=False, unique=True)
    predicted_category = Column(String(80), nullable=False)
    confidence = Column(Float, nullable=False)
    predicted_priority = Column(String(24), nullable=False)
    urgency_score = Column(Float, nullable=False)
    summary = Column(Text, nullable=True)
    prediction_method = Column(String(48), nullable=False, default="local_ml_tfidf_model")
    priority_explanation_json = Column(Text, nullable=True)
    top_keywords_json = Column(Text, nullable=False)
    duplicate_candidates_json = Column(Text, nullable=False)
    model_version = Column(String(40), nullable=False)
    created_at = Column(DateTime, nullable=False, default=utcnow)

    complaint = relationship("Complaint", back_populates="ai_prediction")

    def to_dict(self):
        import json

        return {
            "id": self.id,
            "complaint_id": self.complaint_id,
            "predicted_category": self.predicted_category,
            "confidence": self.confidence,
            "predicted_priority": self.predicted_priority,
            "urgency_score": self.urgency_score,
            "summary": self.summary,
            "prediction_method": self.prediction_method,
            "priority_explanation": json.loads(self.priority_explanation_json or "[]"),
            "top_keywords": json.loads(self.top_keywords_json or "[]"),
            "duplicate_candidates": json.loads(self.duplicate_candidates_json or "[]"),
            "model_version": self.model_version,
            "created_at": self.created_at.isoformat() if self.created_at else None,
        }


class AuditLog(db.Model):
    __tablename__ = "audit_logs"

    id = Column(Integer, primary_key=True, autoincrement=True)
    actor_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    actor_role = Column(String(32), nullable=True)
    action = Column(String(80), nullable=False, index=True)
    resource_type = Column(String(48), nullable=False)
    resource_id = Column(String(64), nullable=True)
    ip_address = Column(String(128), nullable=True)
    user_agent = Column(String(255), nullable=True)
    details_json = Column(Text, nullable=True)
    created_at = Column(DateTime, nullable=False, default=utcnow, index=True)

    actor = relationship("User")

    def to_dict(self):
        import json

        return {
            "id": self.id,
            "actor_id": self.actor_id,
            "actor_name": self.actor.full_name if self.actor else "Anonymous",
            "actor_role": self.actor_role,
            "action": self.action,
            "resource_type": self.resource_type,
            "resource_id": self.resource_id,
            "ip_address": self.ip_address,
            "details": json.loads(self.details_json) if self.details_json else {},
            "created_at": self.created_at.isoformat() if self.created_at else None,
        }


class Notification(db.Model):
    __tablename__ = "notifications"

    id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    complaint_id = Column(Integer, ForeignKey("complaints.id", ondelete="SET NULL"), nullable=True)
    channel = Column(String(24), nullable=False, default="in_app")
    subject = Column(String(200), nullable=False)
    message = Column(Text, nullable=False)
    delivery_status = Column(String(32), nullable=False, default="delivered")
    is_read = Column(Boolean, nullable=False, default=False)
    created_at = Column(DateTime, nullable=False, default=utcnow)

    def to_dict(self):
        return {
            "id": self.id,
            "user_id": self.user_id,
            "complaint_id": self.complaint_id,
            "channel": self.channel,
            "subject": self.subject,
            "message": self.message,
            "delivery_status": self.delivery_status,
            "is_read": self.is_read,
            "created_at": self.created_at.isoformat() if self.created_at else None,
        }


class ComplaintCategory(db.Model):
    __tablename__ = "complaint_categories"

    id = Column(Integer, primary_key=True, autoincrement=True)
    name = Column(String(100), unique=True, nullable=False)
    description = Column(String(255), nullable=True)
    default_department_id = Column(Integer, ForeignKey("departments.id", ondelete="SET NULL"), nullable=True)
    default_sla_hours = Column(Integer, nullable=False, default=48)
    is_active = Column(Boolean, nullable=False, default=True)
    created_at = Column(DateTime, nullable=False, default=utcnow)

    default_department = relationship("Department")

    def to_dict(self):
        return {
            "id": self.id,
            "name": self.name,
            "description": self.description,
            "default_department_id": self.default_department_id,
            "default_department_name": self.default_department.name if self.default_department else None,
            "default_sla_hours": self.default_sla_hours,
            "is_active": self.is_active,
            "created_at": self.created_at.isoformat() if self.created_at else None,
        }


class SystemSetting(db.Model):
    __tablename__ = "system_settings"

    setting_key = Column(String(80), primary_key=True)
    setting_value = Column(String(500), nullable=False)
    description = Column(String(255), nullable=True)
    updated_at = Column(DateTime, nullable=False, default=utcnow, onupdate=utcnow)

    def to_dict(self):
        return {
            "key": self.setting_key,
            "value": self.setting_value,
            "description": self.description,
            "updated_at": self.updated_at.isoformat() if self.updated_at else None,
        }


class BlockchainOutbox(db.Model):
    __tablename__ = "blockchain_transaction_outbox"

    id = Column(Integer, primary_key=True, autoincrement=True)
    complaint_id = Column(Integer, ForeignKey("complaints.id", ondelete="CASCADE"), nullable=False, index=True)
    operation_type = Column(String(48), nullable=False)
    payload_json = Column(Text, nullable=False)
    status = Column(String(24), nullable=False, default="PENDING", index=True)
    attempts = Column(Integer, nullable=False, default=0)
    last_error = Column(Text, nullable=True)
    tx_hash = Column(String(66), nullable=True)
    created_at = Column(DateTime, nullable=False, default=utcnow)
    updated_at = Column(DateTime, nullable=False, default=utcnow, onupdate=utcnow)

    complaint = relationship("Complaint", back_populates="outbox_entries")

    def to_dict(self):
        return {
            "id": self.id,
            "complaint_id": self.complaint_id,
            "tracking_code": self.complaint.tracking_code if self.complaint else None,
            "operation_type": self.operation_type,
            "status": self.status,
            "attempts": self.attempts,
            "last_error": self.last_error,
            "tx_hash": self.tx_hash,
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "updated_at": self.updated_at.isoformat() if self.updated_at else None,
        }


class EscalationHistory(db.Model):
    __tablename__ = "escalation_records"
    __table_args__ = (UniqueConstraint("complaint_id", "level", name="uq_escalation_complaint_level"),)

    id = Column(Integer, primary_key=True, autoincrement=True)
    complaint_id = Column(Integer, ForeignKey("complaints.id", ondelete="CASCADE"), nullable=False, index=True)
    level = Column(Integer, nullable=False, default=1)
    reason = Column(String(255), nullable=False)
    triggered_by = Column(String(64), nullable=False, default="scheduler")
    on_chain_tx_hash = Column(String(66), nullable=True)
    created_at = Column(DateTime, nullable=False, default=utcnow)

    complaint = relationship("Complaint", back_populates="escalation_entries")

    def to_dict(self):
        return {
            "id": self.id,
            "complaint_id": self.complaint_id,
            "tracking_code": self.complaint.tracking_code if self.complaint else None,
            "level": self.level,
            "reason": self.reason,
            "triggered_by": self.triggered_by,
            "on_chain_tx_hash": self.on_chain_tx_hash,
            "created_at": self.created_at.isoformat() if self.created_at else None,
        }


class ComplaintAssignment(db.Model):
    __tablename__ = "complaint_assignments"

    id = Column(Integer, primary_key=True, autoincrement=True)
    complaint_id = Column(Integer, ForeignKey("complaints.id", ondelete="CASCADE"), nullable=False, index=True)
    department_id = Column(Integer, ForeignKey("departments.id", ondelete="RESTRICT"), nullable=False)
    officer_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True)
    assigned_by_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    status = Column(String(24), nullable=False, default="pending")
    remarks = Column(String(500), nullable=True)
    responded_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, nullable=False, default=utcnow)

    complaint = relationship("Complaint", back_populates="assignments")
    officer = relationship("User", foreign_keys=[officer_id])
    assigned_by = relationship("User", foreign_keys=[assigned_by_id])
    department = relationship("Department")

    def to_dict(self):
        return {
            "id": self.id,
            "complaint_id": self.complaint_id,
            "department_id": self.department_id,
            "department_name": self.department.name if self.department else None,
            "officer_id": self.officer_id,
            "officer_name": self.officer.full_name if self.officer else None,
            "assigned_by_id": self.assigned_by_id,
            "status": self.status,
            "remarks": self.remarks,
            "responded_at": self.responded_at.isoformat() if self.responded_at else None,
            "created_at": self.created_at.isoformat() if self.created_at else None,
        }


class ComplaintFeedback(db.Model):
    __tablename__ = "complaint_feedback"

    id = Column(Integer, primary_key=True, autoincrement=True)
    complaint_id = Column(Integer, ForeignKey("complaints.id", ondelete="CASCADE"), unique=True, nullable=False)
    citizen_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    rating = Column(Integer, nullable=False)
    comment = Column(Text, nullable=True)
    resolution_confirmed = Column(Boolean, nullable=False, default=True)
    created_at = Column(DateTime, nullable=False, default=utcnow)

    complaint = relationship("Complaint", back_populates="feedback_record")

    def to_dict(self):
        return {
            "id": self.id,
            "complaint_id": self.complaint_id,
            "citizen_id": self.citizen_id,
            "rating": self.rating,
            "comment": self.comment,
            "resolution_confirmed": self.resolution_confirmed,
            "created_at": self.created_at.isoformat() if self.created_at else None,
        }


class RevokedToken(db.Model):
    __tablename__ = "revoked_tokens"

    id = Column(Integer, primary_key=True, autoincrement=True)
    jti = Column(String(64), unique=True, nullable=False, index=True)
    token_type = Column(String(20), nullable=False, default="access")
    revoked_at = Column(DateTime, nullable=False, default=utcnow)


BlockchainRecord = BlockchainTransaction
EscalationRecord = EscalationHistory
