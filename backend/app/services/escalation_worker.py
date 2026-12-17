import json
import threading
import time
from datetime import datetime, timedelta, timezone

from ..db import session_scope
from ..models import (
    BlockchainOutbox,
    BlockchainTransaction,
    Complaint,
    ComplaintStatusHistory,
    EscalationHistory,
    Notification,
    SystemSetting,
    User,
)
from ..security import compute_text_digest

_WORKER_STARTED = False
_WORKER_LOCK = threading.Lock()


def get_sla_settings(session) -> dict[str, int]:
    rows = {r.setting_key: r.setting_value for r in session.query(SystemSetting).all()}

    def _int(key, default):
        try:
            return max(1, int(rows.get(key, default)))
        except Exception:
            return default

    return {
        "critical": _int("sla_critical_hours", 24),
        "high": _int("sla_high_hours", 48),
        "medium": _int("sla_medium_hours", 120),
        "low": _int("sla_low_hours", 168),
        "grace_hours": max(0, _int("escalation_grace_hours", 0)) if rows.get("escalation_grace_hours", "0") != "0" else 0,
        "auto_enabled": rows.get("auto_escalation_enabled", "true").lower() == "true",
    }


def _notify_once(session, user_id: int, complaint_id: int, subject: str, message: str):
    exists = (
        session.query(Notification.id)
        .filter(
            Notification.user_id == user_id,
            Notification.complaint_id == complaint_id,
            Notification.subject == subject,
        )
        .first()
    )
    if not exists:
        session.add(
            Notification(
                user_id=user_id,
                complaint_id=complaint_id,
                channel="in_app",
                subject=subject,
                message=message,
                delivery_status="delivered",
            )
        )


def run_escalation_and_sla_pass(app, triggered_by: str = "scheduler", actor_id: int | None = None) -> dict:
    """Idempotent SLA deadline warning & multi-level escalation pass backed by DB state."""
    with app.app_context():
        bc_service = app.extensions["blockchain_service"]
        now = datetime.now(timezone.utc).replace(tzinfo=None)
        escalated_codes = []
        warned_codes = []

        with session_scope() as session:
            sla_cfg = get_sla_settings(session)
            grace = timedelta(hours=sla_cfg["grace_hours"])

            open_complaints = (
                session.query(Complaint)
                .filter(
                    Complaint.status.notin_(["resolved", "citizen_confirmation", "closed", "rejected"])
                )
                .all()
            )
            admins = session.query(User).filter(User.role == "admin", User.is_active.is_(True)).all()

            for comp in open_complaints:
                if not comp.sla_deadline:
                    continue

                # 1. Upcoming SLA warning (within 6h before deadline)
                time_left = (comp.sla_deadline - now).total_seconds() / 3600.0
                if 0 < time_left <= 6.0 and comp.assigned_officer_id:
                    subj = f"Upcoming SLA Deadline: {comp.tracking_code}"
                    _notify_once(
                        session,
                        comp.assigned_officer_id,
                        comp.id,
                        subj,
                        f"Grievance '{comp.title}' is due within {round(time_left, 1)}h.",
                    )
                    warned_codes.append(comp.tracking_code)

                # 2. Overdue Escalation Levels (Level 1 at sla_deadline + grace, Level 2 at +24h)
                effective_deadline = comp.sla_deadline + grace
                if now <= effective_deadline:
                    continue

                target_level = None
                if comp.escalation_level == 0:
                    target_level = 1
                elif comp.escalation_level == 1 and now > (effective_deadline + timedelta(hours=24)):
                    target_level = 2

                if target_level is None:
                    continue

                # Idempotency check in EscalationHistory
                already = (
                    session.query(EscalationHistory.id)
                    .filter(
                        EscalationHistory.complaint_id == comp.id,
                        EscalationHistory.level == target_level,
                    )
                    .first()
                )
                if already:
                    continue

                level_label = "Level 1 (Department Head)" if target_level == 1 else "Level 2 (Super Admin / Commissioner)"
                reason = f"Automated {level_label} SLA escalation: deadline ({comp.sla_deadline.isoformat()}) breached."
                digest = compute_text_digest(reason)

                tx_hash = None
                block_num = None
                if comp.on_chain_id and not comp.escalated:
                    try:
                        receipt = bc_service.escalate_complaint(comp.on_chain_id, digest)
                        tx_hash = receipt["tx_hash"]
                        block_num = receipt["block_number"]
                        session.add(
                            BlockchainTransaction(
                                complaint_id=comp.id,
                                tx_type="SLA_AUTO_ESCALATION",
                                tx_hash=tx_hash,
                                block_number=block_num,
                                gas_used=receipt["gas_used"],
                                contract_address=receipt["contract_address"],
                                chain_id=receipt["chain_id"],
                                status="confirmed",
                                payload_hash=digest,
                            )
                        )
                    except Exception as exc:
                        session.add(
                            BlockchainOutbox(
                                complaint_id=comp.id,
                                operation_type="ESCALATE_COMPLAINT",
                                payload_json=json.dumps({"reason_digest": digest}),
                                status="FAILED",
                                attempts=1,
                                last_error=str(exc),
                            )
                        )

                old_status = comp.status
                comp.escalated = True
                comp.escalation_level = target_level
                comp.escalation_reason = reason[:255]
                comp.status = "escalated"

                session.add(
                    EscalationHistory(
                        complaint_id=comp.id,
                        level=target_level,
                        reason=reason[:255],
                        triggered_by=triggered_by,
                        on_chain_tx_hash=tx_hash,
                    )
                )
                session.add(
                    ComplaintStatusHistory(
                        complaint_id=comp.id,
                        actor_id=actor_id,
                        old_status=old_status,
                        new_status="escalated",
                        remarks=reason,
                        remark_digest=digest,
                        on_chain_tx_hash=tx_hash,
                        block_number=block_num,
                    )
                )

                if comp.assigned_officer_id:
                    _notify_once(
                        session,
                        comp.assigned_officer_id,
                        comp.id,
                        f"Overdue Complaint Escalated (L{target_level}): {comp.tracking_code}",
                        reason,
                    )
                if comp.citizen_id:
                    _notify_once(
                        session,
                        comp.citizen_id,
                        comp.id,
                        f"Grievance Escalated (L{target_level}): {comp.tracking_code}",
                        reason,
                    )
                for adm in admins:
                    _notify_once(
                        session,
                        adm.id,
                        comp.id,
                        f"Overdue Case Escalated (L{target_level}): {comp.tracking_code}",
                        reason,
                    )
                escalated_codes.append(comp.tracking_code)

            sweep_setting = (
                session.query(SystemSetting)
                .filter(SystemSetting.setting_key == "last_escalation_sweep_at")
                .first()
            )
            ts_iso = datetime.now(timezone.utc).isoformat()
            if sweep_setting:
                sweep_setting.setting_value = ts_iso
            else:
                session.add(
                    SystemSetting(
                        setting_key="last_escalation_sweep_at",
                        setting_value=ts_iso,
                        description="Timestamp of last completed persistent SLA escalation sweep",
                    )
                )

        return {
            "escalated_count": len(escalated_codes),
            "escalated_codes": escalated_codes,
            "warned_count": len(warned_codes),
        }


def start_escalation_scheduler(app, interval_seconds: int = 60):
    global _WORKER_STARTED
    with _WORKER_LOCK:
        if _WORKER_STARTED:
            return
        _WORKER_STARTED = True

    def _loop():
        # Brief initial delay so startup finishes cleanly
        time.sleep(3)
        while True:
            try:
                run_escalation_and_sla_pass(app, triggered_by="background_scheduler")
            except Exception:
                pass
            time.sleep(max(15, interval_seconds))

    t = threading.Thread(target=_loop, name="civicledger-sla-worker", daemon=True)
    t.start()
