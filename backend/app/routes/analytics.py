import io
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from flask import Blueprint, Response, jsonify, request
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas
from sqlalchemy import func

from ..db import session_scope
from ..models import BlockchainOutbox, BlockchainTransaction, Complaint, Department, User

analytics_bp = Blueprint("analytics", __name__, url_prefix="/api/analytics")

RESOLVED_STATUSES = ("resolved", "citizen_confirmation", "closed")
PENDING_STATUSES = ("submitted", "under_review", "verified", "assigned")
IN_PROGRESS_STATUSES = ("in_progress", "reopened", "escalated")


def _parse_dt(val: str | None, end_of_day: bool = False):
    if not val:
        return None
    try:
        dt = datetime.strptime(val.strip()[:10], "%Y-%m-%d")
        return dt.replace(hour=23, minute=59, second=59) if end_of_day else dt
    except ValueError:
        return None


def build_analytics_payload(session, start_date: str | None = None, end_date: str | None = None, department_id: int | None = None) -> dict:
    """Compute real database aggregations with date-range & department filtering."""
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    start_dt = _parse_dt(start_date, end_of_day=False)
    end_dt = _parse_dt(end_date, end_of_day=True)

    conds = []
    if start_dt:
        conds.append(Complaint.created_at >= start_dt)
    if end_dt:
        conds.append(Complaint.created_at <= end_dt)
    if department_id:
        conds.append(Complaint.department_id == int(department_id))

    filtered_q = session.query(Complaint).filter(*conds)
    total = filtered_q.count()
    resolved_count = filtered_q.filter(Complaint.status.in_(RESOLVED_STATUSES)).count()
    pending_count = filtered_q.filter(Complaint.status.in_(PENDING_STATUSES)).count()
    in_progress_count = filtered_q.filter(Complaint.status.in_(IN_PROGRESS_STATUSES)).count()
    escalated_count = filtered_q.filter(Complaint.escalated.is_(True)).count()
    open_count = filtered_q.filter(Complaint.status.notin_(RESOLVED_STATUSES + ("rejected",))).count()
    sla_breached_count = (
        filtered_q.filter(
            Complaint.status.notin_(RESOLVED_STATUSES + ("rejected",)),
            Complaint.sla_deadline < now,
        ).count()
    )
    total_upvotes = (
        session.query(func.coalesce(func.sum(Complaint.upvote_count), 0)).filter(*conds).scalar() or 0
    )

    tx_q = session.query(func.count(BlockchainTransaction.id)).join(Complaint, BlockchainTransaction.complaint_id == Complaint.id).filter(*conds)
    total_txs = tx_q.scalar() or 0

    bc_confirmed = filtered_q.filter(Complaint.blockchain_status == "CONFIRMED").count()
    bc_pending = filtered_q.filter(Complaint.blockchain_status == "PENDING").count()
    bc_failed = filtered_q.filter(Complaint.blockchain_status == "FAILED").count()
    outbox_pending = (
        session.query(func.count(BlockchainOutbox.id))
        .join(Complaint, BlockchainOutbox.complaint_id == Complaint.id)
        .filter(BlockchainOutbox.status.in_(["PENDING", "FAILED"]), *conds)
        .scalar()
        or 0
    )

    resolved_rows = (
        session.query(Complaint.created_at, Complaint.resolved_at, Complaint.department_id)
        .filter(
            Complaint.status.in_(RESOLVED_STATUSES),
            Complaint.resolved_at.isnot(None),
            *conds,
        )
        .all()
    )
    if resolved_rows:
        hours_list = [max(0.1, (r.resolved_at - r.created_at).total_seconds() / 3600.0) for r in resolved_rows]
        avg_resolution_hours = round(sum(hours_list) / len(hours_list), 2)
        min_resolution_hours = round(min(hours_list), 2)
        max_resolution_hours = round(max(hours_list), 2)
    else:
        avg_resolution_hours = None
        min_resolution_hours = None
        max_resolution_hours = None

    resolution_rate = round((resolved_count / total) * 100.0, 1) if total > 0 else 0.0
    sla_compliance_rate = round(((total - sla_breached_count) / total) * 100.0, 1) if total > 0 else None

    status_rows = (
        session.query(Complaint.status, func.count(Complaint.id))
        .filter(*conds)
        .group_by(Complaint.status)
        .all()
    )
    by_status = [{"status": s, "count": c} for s, c in status_rows]

    category_rows = (
        session.query(Complaint.category, func.count(Complaint.id))
        .filter(*conds)
        .group_by(Complaint.category)
        .order_by(func.count(Complaint.id).desc())
        .all()
    )
    by_category = [{"category": cat, "count": c} for cat, c in category_rows]

    priority_rows = (
        session.query(Complaint.priority, func.count(Complaint.id))
        .filter(*conds)
        .group_by(Complaint.priority)
        .all()
    )
    by_priority = [{"priority": p, "count": c} for p, c in priority_rows]

    area_rows = (
        session.query(Complaint.city, Complaint.ward_number, func.count(Complaint.id))
        .filter(*conds)
        .group_by(Complaint.city, Complaint.ward_number)
        .order_by(func.count(Complaint.id).desc())
        .limit(10)
        .all()
    )
    repeated_areas = [
        {
            "city": city,
            "ward_number": ward or "All Wards",
            "area_label": f"{city} • {ward or 'General'}",
            "count": cnt,
        }
        for city, ward, cnt in area_rows
    ]

    top_issues_rows = (
        filtered_q.order_by(Complaint.upvote_count.desc(), Complaint.created_at.desc()).limit(5).all()
    )
    most_reported_issues = [
        {
            "tracking_code": c.tracking_code,
            "title": c.title,
            "category": c.category,
            "priority": c.priority,
            "upvote_count": c.upvote_count,
            "status": c.status,
        }
        for c in top_issues_rows
    ]

    # Department distribution + per-dept resolution time analytics
    dept_rows = session.query(Department).order_by(Department.id.asc()).all()
    all_filtered = filtered_q.all()
    by_department = []
    for dept in dept_rows:
        if department_id and dept.id != int(department_id):
            continue
        d_items = [c for c in all_filtered if c.department_id == dept.id]
        d_total = len(d_items)
        d_res = [c for c in d_items if c.status in RESOLVED_STATUSES]
        d_breached = [c for c in d_items if c.status not in RESOLVED_STATUSES + ("rejected",) and c.sla_deadline and c.sla_deadline < now]
        d_hours = [max(0.1, (c.resolved_at - c.created_at).total_seconds() / 3600.0) for c in d_res if c.resolved_at]
        by_department.append(
            {
                "department_id": dept.id,
                "department": dept.name,
                "code": dept.code,
                "total": d_total,
                "resolved": len(d_res),
                "open": d_total - len(d_res),
                "overdue": len(d_breached),
                "avg_resolution_hours": round(sum(d_hours) / len(d_hours), 2) if d_hours else None,
            }
        )

    # Officer performance metrics
    officers = session.query(User).filter(User.role == "officer", User.is_active.is_(True)).all()
    officer_performance = []
    for off in officers:
        if department_id and off.department_id != int(department_id):
            continue
        o_items = [c for c in all_filtered if c.assigned_officer_id == off.id]
        o_res = [c for c in o_items if c.status in RESOLVED_STATUSES]
        o_overdue = [c for c in o_items if c.status not in RESOLVED_STATUSES + ("rejected",) and c.sla_deadline and c.sla_deadline < now]
        o_hours = [max(0.1, (c.resolved_at - c.created_at).total_seconds() / 3600.0) for c in o_res if c.resolved_at]
        officer_performance.append(
            {
                "officer_id": off.id,
                "officer_name": off.full_name,
                "department_name": off.department.name if off.department else "N/A",
                "assigned_count": len(o_items),
                "resolved_count": len(o_res),
                "overdue_count": len(o_overdue),
                "avg_resolution_hours": round(sum(o_hours) / len(o_hours), 2) if o_hours else None,
            }
        )

    # 14-day daily trend + Weekly trends + Monthly trends
    cutoff = now - timedelta(days=13)
    daily_map = {
        (cutoff + timedelta(days=i)).strftime("%Y-%m-%d"): {"date": (cutoff + timedelta(days=i)).strftime("%Y-%m-%d"), "submitted": 0, "resolved": 0}
        for i in range(14)
    }
    weekly_map = defaultdict(lambda: {"submitted": 0, "resolved": 0})
    monthly_map = defaultdict(lambda: {"submitted": 0, "resolved": 0})

    for c in all_filtered:
        d_str = c.created_at.strftime("%Y-%m-%d")
        is_res = c.status in RESOLVED_STATUSES
        if d_str in daily_map:
            daily_map[d_str]["submitted"] += 1
            if is_res:
                daily_map[d_str]["resolved"] += 1
        yr, wk, _ = c.created_at.isocalendar()
        wk_key = f"{yr}-W{wk:02d}"
        weekly_map[wk_key]["submitted"] += 1
        if is_res:
            weekly_map[wk_key]["resolved"] += 1
        mo_key = c.created_at.strftime("%Y-%m")
        monthly_map[mo_key]["submitted"] += 1
        if is_res:
            monthly_map[mo_key]["resolved"] += 1

    weekly_trends = [{"week": k, **v} for k, v in sorted(weekly_map.items())]
    monthly_trends = [{"month": k, **v} for k, v in sorted(monthly_map.items())]

    geo_heatmap = [
        {
            "tracking_code": c.tracking_code,
            "latitude": round(c.latitude, 2) if not c.share_exact_location else c.latitude,
            "longitude": round(c.longitude, 2) if not c.share_exact_location else c.longitude,
            "priority": c.priority,
            "category": c.category,
            "status": c.status,
            "city": c.city,
        }
        for c in all_filtered
        if c.is_public and c.latitude is not None and c.longitude is not None
    ]

    return {
        "has_data": total > 0,
        "filters": {
            "start_date": start_date or None,
            "end_date": end_date or None,
            "department_id": int(department_id) if department_id else None,
        },
        "kpis": {
            "total_complaints": total,
            "open_complaints": open_count,
            "pending_complaints": pending_count,
            "in_progress_complaints": in_progress_count,
            "resolved_complaints": resolved_count,
            "escalated_complaints": escalated_count,
            "sla_breached_complaints": sla_breached_count,
            "overdue_complaints": sla_breached_count,
            "resolution_rate_pct": resolution_rate,
            "sla_compliance_pct": sla_compliance_rate if sla_compliance_rate is not None else 0.0,
            "avg_resolution_hours": avg_resolution_hours if avg_resolution_hours is not None else 0.0,
            "total_upvotes": int(total_upvotes),
            "blockchain_transactions": total_txs,
            "outbox_pending_or_failed": outbox_pending,
        },
        "resolution_time_analytics": {
            "sample_size": len(resolved_rows),
            "avg_hours": avg_resolution_hours,
            "min_hours": min_resolution_hours,
            "max_hours": max_resolution_hours,
        },
        "blockchain_verification_stats": {
            "confirmed": bc_confirmed,
            "pending": bc_pending,
            "failed": bc_failed,
            "total_transactions": total_txs,
            "outbox_pending_or_failed": outbox_pending,
        },
        "by_status": by_status,
        "by_category": by_category,
        "by_priority": by_priority,
        "by_department": by_department,
        "repeated_areas": repeated_areas,
        "most_reported_issues": most_reported_issues,
        "officer_performance": officer_performance,
        "daily_trend": list(daily_map.values()),
        "weekly_trends": weekly_trends,
        "monthly_trends": monthly_trends,
        "geo_heatmap": geo_heatmap,
    }


def generate_analytics_pdf(payload: dict) -> bytes:
    buf = io.BytesIO()
    pdf = canvas.Canvas(buf, pagesize=A4)
    width, height = A4

    pdf.setFillColorRGB(0.09, 0.23, 0.38)
    pdf.rect(0, height - 80, width, 80, fill=1, stroke=0)
    pdf.setFillColorRGB(1, 1, 1)
    pdf.setFont("Helvetica-Bold", 16)
    pdf.drawString(40, height - 38, "CIVICLEDGER — GOVERNANCE & ANALYTICS SUMMARY REPORT")
    pdf.setFont("Helvetica", 9)
    flt = payload.get("filters", {})
    pdf.drawString(
        40,
        height - 58,
        f"Generated UTC: {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M')} | "
        f"Date Range: {flt.get('start_date') or 'All'} to {flt.get('end_date') or 'All'} | "
        f"Dept Filter: {flt.get('department_id') or 'All'}",
    )

    kpis = payload["kpis"]
    rta = payload["resolution_time_analytics"]
    bcs = payload["blockchain_verification_stats"]

    pdf.setFillColorRGB(0.15, 0.20, 0.27)
    y = height - 115
    pdf.setFont("Helvetica-Bold", 12)
    pdf.drawString(40, y, "1. Key Grievance Metrics (Live Database Records)")
    y -= 20
    pdf.setFont("Helvetica", 10)
    summary_rows = [
        f"Total Grievances: {kpis['total_complaints']} | Resolved: {kpis['resolved_complaints']} | Pending: {kpis['pending_complaints']} | In-Progress: {kpis['in_progress_complaints']}",
        f"Overdue / SLA Breached: {kpis['overdue_complaints']} | Escalated: {kpis['escalated_complaints']} | SLA Compliance: {kpis['sla_compliance_pct']}%",
        f"Resolution Time (Avg / Min / Max hrs): {rta['avg_hours'] or 'N/A'} / {rta['min_hours'] or 'N/A'} / {rta['max_hours'] or 'N/A'} (n={rta['sample_size']})",
        f"Blockchain Integrity: Confirmed={bcs['confirmed']} | Pending={bcs['pending']} | Failed={bcs['failed']} | Total On-Chain Txs={bcs['total_transactions']}",
    ]
    for line in summary_rows:
        pdf.drawString(45, y, line)
        y -= 18

    y -= 10
    pdf.setFont("Helvetica-Bold", 12)
    pdf.drawString(40, y, "2. Department Distribution")
    y -= 18
    pdf.setFont("Helvetica", 9.5)
    for d in payload["by_department"][:10]:
        pdf.drawString(
            45,
            y,
            f"{d['code']} - {d['department']}: Total={d['total']}, Resolved={d['resolved']}, Overdue={d['overdue']}, Avg={d['avg_resolution_hours'] or 'N/A'}h",
        )
        y -= 15

    y -= 10
    pdf.setFont("Helvetica-Bold", 12)
    pdf.drawString(40, y, "3. Officer Performance")
    y -= 18
    pdf.setFont("Helvetica", 9.5)
    for off in payload["officer_performance"][:8]:
        pdf.drawString(
            45,
            y,
            f"{off['officer_name']} ({off['department_name']}): Assigned={off['assigned_count']}, Resolved={off['resolved_count']}, Overdue={off['overdue_count']}",
        )
        y -= 15

    pdf.setFont("Helvetica-Oblique", 8)
    pdf.drawString(40, 42, "CivicLedger Academic E-Governance Prototype — Calculated strictly from live SQL & EVM records.")
    pdf.showPage()
    pdf.save()
    return buf.getvalue()


@analytics_bp.get("/overview")
def analytics_overview():
    """Compute real live database & AI analytics aggregations with zero hardcoded values."""
    start_date = request.args.get("start_date")
    end_date = request.args.get("end_date")
    dept_id = request.args.get("department_id", type=int)

    with session_scope() as session:
        return jsonify(build_analytics_payload(session, start_date, end_date, dept_id))
