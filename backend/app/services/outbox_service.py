import json
from datetime import timezone

from ..models import (
    BlockchainOutbox,
    BlockchainTransaction,
    Complaint,
    ComplaintStatusHistory,
    ComplaintUpvote,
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


def _dispatch_outbox_tx(
    session,
    complaint: Complaint,
    operation_type: str,
    payload: dict,
    tx_type: str,
    payload_hash: str | None,
    call_fn,
) -> tuple[dict | None, BlockchainOutbox]:
    """Record outbox intent and attempt EVM tx; queue cleanly as FAILED on RPC outage."""
    outbox = BlockchainOutbox(
        complaint_id=complaint.id,
        operation_type=operation_type,
        payload_json=json.dumps(payload),
        status="PENDING",
        attempts=1,
    )
    session.add(outbox)
    session.flush()

    try:
        receipt = call_fn()
        outbox.status = "CONFIRMED"
        outbox.tx_hash = receipt["tx_hash"]
        outbox.last_error = None
        session.add(
            BlockchainTransaction(
                complaint_id=complaint.id,
                tx_type=tx_type,
                tx_hash=receipt["tx_hash"],
                block_number=receipt["block_number"],
                gas_used=receipt["gas_used"],
                contract_address=receipt["contract_address"],
                chain_id=receipt["chain_id"],
                status="confirmed",
                payload_hash=payload_hash,
            )
        )
        return receipt, outbox
    except Exception as exc:
        err_str = str(exc)
        outbox.status = "FAILED"
        outbox.last_error = err_str
        _notify_admins_bc_failure(session, complaint, operation_type, err_str)
        return None, outbox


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

    receipt, outbox = _dispatch_outbox_tx(
        session=session,
        complaint=complaint,
        operation_type="REGISTER_COMPLAINT",
        payload=payload,
        tx_type="REGISTER_COMPLAINT",
        payload_hash=complaint.complaint_hash,
        call_fn=lambda: bc_service.register_complaint(
            complaint_hash_hex=payload["complaint_hash"],
            tracking_code=payload["tracking_code"],
            category=payload["category"],
            priority=payload["priority"],
            evidence_digest=payload["evidence_digest"],
            sla_deadline_ts=payload["sla_deadline_ts"],
        ),
    )

    if receipt:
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
        if first_hist:
            first_hist.on_chain_tx_hash = receipt["tx_hash"]
            first_hist.block_number = receipt["block_number"]
    else:
        complaint.blockchain_status = "FAILED"
        complaint.blockchain_error = outbox.last_error

    return outbox


def dispatch_status_update(
    session,
    complaint: Complaint,
    new_status: str,
    remark_digest: str,
    evidence_digest: str = "",
    tx_type: str = "STATUS_UPDATE",
    bc_service=None,
) -> tuple[dict | None, BlockchainOutbox]:
    """Attempt status update on-chain or queue cleanly in BlockchainOutbox when offline."""
    payload = {
        "new_status": new_status,
        "remark_digest": remark_digest,
        "evidence_digest": evidence_digest or "",
        "tx_type": tx_type,
    }

    def _call():
        if not complaint.on_chain_id:
            raise RuntimeError("Complaint awaiting initial on-chain registration; queued status update in outbox.")
        return bc_service.update_status(
            on_chain_id=complaint.on_chain_id,
            new_status=new_status,
            remark_digest=remark_digest,
            resolution_evidence_digest=evidence_digest or "",
        )

    return _dispatch_outbox_tx(
        session=session,
        complaint=complaint,
        operation_type="STATUS_UPDATE",
        payload=payload,
        tx_type=tx_type,
        payload_hash=remark_digest,
        call_fn=_call,
    )


def dispatch_escalate_complaint(
    session,
    complaint: Complaint,
    reason_digest: str,
    bc_service,
) -> tuple[dict | None, BlockchainOutbox]:
    """Attempt escalation on-chain or queue cleanly in BlockchainOutbox when offline."""
    payload = {"reason_digest": reason_digest}

    def _call():
        if not complaint.on_chain_id:
            raise RuntimeError("Complaint awaiting initial on-chain registration; queued escalation in outbox.")
        return bc_service.escalate_complaint(complaint.on_chain_id, reason_digest)

    return _dispatch_outbox_tx(
        session=session,
        complaint=complaint,
        operation_type="ESCALATE_COMPLAINT",
        payload=payload,
        tx_type="ESCALATE_COMPLAINT",
        payload_hash=reason_digest,
        call_fn=_call,
    )


def dispatch_upvote_complaint(
    session,
    complaint: Complaint,
    citizen_hash: str,
    bc_service,
) -> tuple[dict | None, BlockchainOutbox]:
    """Attempt upvote on-chain or queue cleanly in BlockchainOutbox when offline."""
    payload = {"citizen_hash": citizen_hash}

    def _call():
        if not complaint.on_chain_id:
            raise RuntimeError("Complaint awaiting initial on-chain registration; queued upvote in outbox.")
        return bc_service.upvote_complaint(complaint.on_chain_id, citizen_hash)

    return _dispatch_outbox_tx(
        session=session,
        complaint=complaint,
        operation_type="UPVOTE_COMPLAINT",
        payload=payload,
        tx_type="UPVOTE_COMPLAINT",
        payload_hash=citizen_hash,
        call_fn=_call,
    )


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
        elif outbox.operation_type == "STATUS_UPDATE":
            if not complaint.on_chain_id:
                raise RuntimeError("Cannot record status update before complaint is registered on-chain.")
            receipt = bc_service.update_status(
                on_chain_id=complaint.on_chain_id,
                new_status=payload["new_status"],
                remark_digest=payload["remark_digest"],
                resolution_evidence_digest=payload.get("evidence_digest", ""),
            )
            hist_row = (
                session.query(ComplaintStatusHistory)
                .filter(
                    ComplaintStatusHistory.complaint_id == complaint.id,
                    ComplaintStatusHistory.new_status == payload["new_status"],
                    ComplaintStatusHistory.remark_digest == payload["remark_digest"],
                    ComplaintStatusHistory.on_chain_tx_hash.is_(None),
                )
                .order_by(ComplaintStatusHistory.id.asc())
                .first()
            )
            if hist_row:
                hist_row.on_chain_tx_hash = receipt["tx_hash"]
                hist_row.block_number = receipt["block_number"]
        elif outbox.operation_type == "ESCALATE_COMPLAINT":
            if not complaint.on_chain_id:
                raise RuntimeError("Cannot escalate before complaint is registered on-chain.")
            receipt = bc_service.escalate_complaint(complaint.on_chain_id, payload["reason_digest"])
        elif outbox.operation_type == "UPVOTE_COMPLAINT":
            if not complaint.on_chain_id:
                raise RuntimeError("Cannot upvote before complaint is registered on-chain.")
            receipt = bc_service.upvote_complaint(complaint.on_chain_id, payload["citizen_hash"])
            up_row = (
                session.query(ComplaintUpvote)
                .filter(
                    ComplaintUpvote.complaint_id == complaint.id,
                    ComplaintUpvote.citizen_hash == payload["citizen_hash"],
                    ComplaintUpvote.on_chain_tx_hash.is_(None),
                )
                .first()
            )
            if up_row:
                up_row.on_chain_tx_hash = receipt["tx_hash"]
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
                payload_hash=(
                    payload.get("complaint_hash")
                    or payload.get("remark_digest")
                    or payload.get("reason_digest")
                    or payload.get("citizen_hash")
                ),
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
