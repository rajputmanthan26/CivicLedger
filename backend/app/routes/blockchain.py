from flask import Blueprint, current_app, jsonify, request
from flask_jwt_extended import get_jwt

from ..config import Config
from ..db import session_scope
from ..models import BlockchainOutbox, BlockchainTransaction, Complaint
from ..security import current_user_id, record_audit_log, role_required
from ..services.outbox_service import retry_outbox_entry

blockchain_bp = Blueprint("blockchain", __name__, url_prefix="/api/blockchain")

CHAIN_NAMES = {
    31337: "Hardhat Local EVM",
    11155111: "Ethereum Sepolia Testnet",
    1: "Ethereum Mainnet",
}


def _explorer_link(chain_id: int | None, tx_hash: str | None) -> str | None:
    if not tx_hash:
        return None
    if chain_id == 11155111:
        return f"{Config.SEPOLIA_EXPLORER_BASE}/tx/{tx_hash}"
    return None


@blockchain_bp.get("/status")
def blockchain_status():
    bc = current_app.extensions["blockchain_service"]
    st = bc.get_status()
    cid = st.get("chain_id")
    st["network_name"] = CHAIN_NAMES.get(cid, f"EVM Chain #{cid}" if cid else "Offline")
    st["explorer_base_url"] = Config.SEPOLIA_EXPLORER_BASE if cid == 11155111 else None
    return jsonify(st)


@blockchain_bp.get("/transactions")
def list_transactions():
    limit = min(int(request.args.get("limit", 25)), 100)
    with session_scope() as session:
        rows = (
            session.query(BlockchainTransaction, Complaint.tracking_code, Complaint.title)
            .join(Complaint, BlockchainTransaction.complaint_id == Complaint.id)
            .order_by(BlockchainTransaction.created_at.desc())
            .limit(limit)
            .all()
        )
        txs = []
        for tx, tracking_code, title in rows:
            d = tx.to_dict()
            d["tracking_code"] = tracking_code
            d["complaint_title"] = title
            d["network_name"] = CHAIN_NAMES.get(tx.chain_id, f"EVM #{tx.chain_id}")
            d["explorer_url"] = _explorer_link(tx.chain_id, tx.tx_hash)
            txs.append(d)
    return jsonify({"transactions": txs})


@blockchain_bp.get("/verify/<tracking_code>")
def verify_by_tracking_code(tracking_code: str):
    bc = current_app.extensions["blockchain_service"]
    with session_scope() as session:
        complaint = (
            session.query(Complaint)
            .filter(Complaint.tracking_code == tracking_code.strip().upper())
            .first()
        )
        if not complaint:
            return jsonify({"error": f"Complaint '{tracking_code}' not found."}), 404

        if complaint.blockchain_status != "CONFIRMED" or not complaint.on_chain_id:
            return jsonify(
                {
                    "verified": False,
                    "tracking_code": complaint.tracking_code,
                    "blockchain_status": complaint.blockchain_status,
                    "blockchain_error": complaint.blockchain_error,
                    "error": f"Complaint blockchain status is '{complaint.blockchain_status}'. Retry outbox submission before verification.",
                }
            ), 400

        try:
            proof = bc.verify_complaint(complaint.on_chain_id, complaint.complaint_hash)
        except Exception as exc:
            return jsonify({"error": str(exc)}), 503

        chain_id = proof.get("chain_id")
        return jsonify(
            {
                "tracking_code": complaint.tracking_code,
                "hash_schema_version": complaint.hash_schema_version,
                "blockchain_status": complaint.blockchain_status,
                "network_name": CHAIN_NAMES.get(chain_id, f"EVM #{chain_id}"),
                "explorer_url": _explorer_link(chain_id, complaint.on_chain_tx_hash),
                "db_complaint_hash": complaint.complaint_hash,
                "db_status": complaint.status,
                "db_upvote_count": complaint.upvote_count,
                "proof": proof,
            }
        )


@blockchain_bp.get("/outbox")
@role_required("admin", "auditor", "officer")
def list_outbox():
    with session_scope() as session:
        rows = (
            session.query(BlockchainOutbox)
            .order_by(BlockchainOutbox.created_at.desc())
            .limit(50)
            .all()
        )
        return jsonify({"outbox": [r.to_dict() for r in rows]})


@blockchain_bp.post("/outbox/<int:outbox_id>/retry")
@role_required("admin", "officer")
def retry_single_outbox(outbox_id: int):
    uid = current_user_id()
    role = get_jwt().get("role")
    bc_service = current_app.extensions["blockchain_service"]

    with session_scope() as session:
        outbox = session.query(BlockchainOutbox).filter(BlockchainOutbox.id == outbox_id).first()
        if not outbox:
            return jsonify({"error": "Outbox entry not found."}), 404
        res = retry_outbox_entry(session, outbox, bc_service)
        record_audit_log(
            session,
            actor_id=uid,
            actor_role=role,
            action="BLOCKCHAIN_OUTBOX_RETRIED",
            resource_type="blockchain_outbox",
            resource_id=outbox_id,
            details=res,
        )
        code = 200 if res.get("status") == "CONFIRMED" else 503
        return jsonify(res), code


@blockchain_bp.post("/outbox/retry-all")
@role_required("admin")
def retry_all_outbox():
    uid = current_user_id()
    role = get_jwt().get("role")
    bc_service = current_app.extensions["blockchain_service"]

    results = []
    with session_scope() as session:
        pending = (
            session.query(BlockchainOutbox)
            .filter(BlockchainOutbox.status.in_(["PENDING", "FAILED"]))
            .order_by(BlockchainOutbox.created_at.asc())
            .all()
        )
        for ob in pending:
            results.append(retry_outbox_entry(session, ob, bc_service))

        record_audit_log(
            session,
            actor_id=uid,
            actor_role=role,
            action="BLOCKCHAIN_OUTBOX_RETRY_ALL",
            resource_type="blockchain_outbox",
            details={"attempted": len(results)},
        )
    return jsonify({"attempted": len(results), "results": results})
