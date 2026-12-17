import json
from datetime import timezone

from ..models import (
    BlockchainOutbox,
    BlockchainTransaction,
    Complaint,
    ComplaintStatusHistory,
    Notification,
    User,
)


def _notify_admins_bc_failure(session, complaint: Complaint, operation_type: str, err_msg: str):
    admins = session.query(User).filter(User.role == "admin", User.is_active.is_(True)).all()
    for adm in admins:
        session.add(
            Notification(
                user_id=adm.id,
                complaint_id=complaint.id,
                channel="in_app",
                subject=f"Blockchain Tx Failed: {complaint.tracking_code}",
                message=f"Operation {operation_type} failed ({err_msg[:180]}). Queued in outbox for retry.",
            )
        )


def dispatch_register_complaint(
    session,
    complaint: Complaint,
    evidence_digest: str,
    bc_service,
) -> BlockchainOutbox:
    """Persist outbox intent and attempt real EVM registration; never fakes tx on failure."""
    payload = {
        "complaint_hash": complaint.complaint_hash,
        "tracking_code": complaint.tracking_code,
        "category": complaint.category,
        "priority": complaint.priority,
        "evidence_digest": evidence_digest or "",
        "sla_deadline_ts": int(complaint.sla_deadline.replace(tzinfo=timezone.utc).timestamp()),
    }
    outbox = BlockchainOutbox(
        complaint_id=complaint.id,
        operation_type="REGISTER_COMPLAINT",
        payload_json=json.dumps(payload),
        status="PENDING",
        attempts=1,
    )
    session.add(outbox)
    session.flush()

    try:
        receipt = bc_service.register_complaint(
            complaint_hash_hex=payload["complaint_hash"],
            tracking_code=payload["tracking_code"],
            category=payload["category"],
            priority=payload["priority"],
            evidence_digest=payload["evidence_digest"],
            sla_deadline_ts=payload["sla_deadline_ts"],
        )
        complaint.on_chain_id = receipt["on_chain_id"]
        complaint.on_chain_tx_hash = receipt["tx_hash"]
        complaint.blockchain_status = "CONFIRMED"
        complaint.blockchain_error = None

        outbox.status = "CONFIRMED"
        outbox.tx_hash = receipt["tx_hash"]
        outbox.last_error = None

        session.add(
            BlockchainTransaction(
                complaint_id=complaint.id,
                tx_type="REGISTER_COMPLAINT",
                tx_hash=receipt["tx_hash"],
                block_number=receipt["block_number"],
                gas_used=receipt["gas_used"],
                contract_address=receipt["contract_address"],
                chain_id=receipt["chain_id"],
                status="confirmed",
                payload_hash=complaint.complaint_hash,
            )
        )
        # Update initial history row with confirmed tx hash
        first_hist = (
            session.query(ComplaintStatusHistory)
            .filter(ComplaintStatusHistory.complaint_id == complaint.id)
            .order_by(ComplaintStatusHistory.id.asc())
            .first()
        )
        if first_hist:
            first_hist.on_chain_tx_hash = receipt["tx_hash"]
            first_hist.block_number = receipt["block_number"]

    except Exception as exc:
        err_str = str(exc)
        complaint.blockchain_status = "FAILED"
        complaint.blockchain_error = err_str
        outbox.status = "FAILED"
        outbox.last_error = err_str
        _notify_admins_bc_failure(session, complaint, "REGISTER_COMPLAINT", err_str)

    return outbox


def retry_outbox_entry(session, outbox: BlockchainOutbox, bc_service) -> dict:
    """Retry a PENDING or FAILED outbox transaction cleanly."""
    if outbox.status == "CONFIRMED":
        return {"id": outbox.id, "status": "CONFIRMED", "already_confirmed": True, "tx_hash": outbox.tx_hash}

    complaint = session.query(Complaint).filter(Complaint.id == outbox.complaint_id).first()
    if not complaint:
        raise ValueError("Associated complaint not found.")

    payload = json.loads(outbox.payload_json or "{}")
    outbox.attempts += 1

    try:
        if outbox.operation_type == "REGISTER_COMPLAINT":
            receipt = bc_service.register_complaint(
                complaint_hash_hex=payload["complaint_hash"],
                tracking_code=payload["tracking_code"],
                category=payload["category"],
                priority=payload["priority"],
                evidence_digest=payload.get("evidence_digest", ""),
                sla_deadline_ts=payload["sla_deadline_ts"],
            )
            complaint.on_chain_id = receipt["on_chain_id"]
            complaint.on_chain_tx_hash = receipt["tx_hash"]
            complaint.blockchain_status = "CONFIRMED"
            complaint.blockchain_error = None
            first_hist = (
                session.query(ComplaintStatusHistory)
                .filter(ComplaintStatusHistory.complaint_id == complaint.id)
                .order_by(ComplaintStatusHistory.id.asc())
                .first()
            )
            if first_hist and not first_hist.on_chain_tx_hash:
                first_hist.on_chain_tx_hash = receipt["tx_hash"]
                first_hist.block_number = receipt["block_number"]
        elif outbox.operation_type == "ESCALATE_COMPLAINT":
            if not complaint.on_chain_id:
                raise RuntimeError("Cannot escalate before complaint is registered on-chain.")
            receipt = bc_service.escalate_complaint(complaint.on_chain_id, payload["reason_digest"])
        else:
            raise ValueError(f"Unsupported outbox operation: {outbox.operation_type}")

        outbox.status = "CONFIRMED"
        outbox.tx_hash = receipt["tx_hash"]
        outbox.last_error = None

        session.add(
            BlockchainTransaction(
                complaint_id=complaint.id,
                tx_type=f"{outbox.operation_type}_RETRY",
                tx_hash=receipt["tx_hash"],
                block_number=receipt["block_number"],
                gas_used=receipt["gas_used"],
                contract_address=receipt["contract_address"],
                chain_id=receipt["chain_id"],
                status="confirmed",
                payload_hash=payload.get("complaint_hash") or payload.get("reason_digest"),
            )
        )
        return {"id": outbox.id, "status": "CONFIRMED", "tx_hash": receipt["tx_hash"], "block_number": receipt["block_number"]}
    except Exception as exc:
        err_str = str(exc)
        outbox.status = "FAILED"
        outbox.last_error = err_str
        complaint.blockchain_error = err_str
        if outbox.operation_type == "REGISTER_COMPLAINT":
            complaint.blockchain_status = "FAILED"
        return {"id": outbox.id, "status": "FAILED", "error": err_str}
