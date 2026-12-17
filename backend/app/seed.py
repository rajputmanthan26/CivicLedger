import json
from datetime import datetime, timedelta, timezone

from .db import session_scope
from .ml.corpus import CATEGORY_DEPARTMENT_MAP
from .models import (
    AIPrediction,
    BlockchainTransaction,
    CitizenProfile,
    Complaint,
    ComplaintAssignment,
    ComplaintCategory,
    ComplaintFeedback,
    ComplaintStatusHistory,
    Department,
    Notification,
    OfficerProfile,
    SystemSetting,
    User,
)
from .security import compute_complaint_keccak_hash, compute_text_digest, hash_password


SAMPLE_DEPARTMENTS = [
    ("DEPT-ROADS", "Roads & Bridges Engineering", "Asphalt roads, potholes, footpaths, and road resurfacing", 72, "roads-cell@civicledger.edu"),
    ("DEPT-WATER", "Water Supply Department", "Drinking water distribution, pipeline bursts, and water pressure", 24, "water-cell@civicledger.edu"),
    ("DEPT-WASTE", "Sanitation & Solid Waste", "Garbage collection, street sweeping, fogging, and public toilets", 24, "waste-cell@civicledger.edu"),
    ("DEPT-LIGHT", "Street Lighting Division", "LED street lamps, high-mast lights, and feeder timers", 24, "lighting-cell@civicledger.edu"),
    ("DEPT-DRAIN", "Drainage & Sewerage Cell", "Underground sewer lines, manholes, stormwater nallahs, and desilting", 36, "drainage-cell@civicledger.edu"),
    ("DEPT-INFRA", "Public Works & Infrastructure", "Bus shelters, foot overbridges, libraries, parks, and civic halls", 72, "infra-cell@civicledger.edu"),
    ("DEPT-POWER", "Electricity Distribution Cell", "Transformers, overhead cables, feeder boxes, and voltage hazards", 18, "power-cell@civicledger.edu"),
    ("DEPT-SAFETY", "Public Safety & Traffic Engineering", "Traffic signals, CCTV, guardrails, fire hydrants, and road signage", 24, "safety-cell@civicledger.edu"),
    ("DEPT-CIVIC", "General Civic Grievance Cell", "Stray animal control, encroachments, tree pruning, and misc issues", 96, "civic-cell@civicledger.edu"),
]

DEFAULT_SETTINGS = [
    ("sla_critical_hours", "24", "Default SLA hours for CRITICAL priority complaints"),
    ("sla_high_hours", "48", "Default SLA hours for HIGH priority complaints"),
    ("sla_medium_hours", "120", "Default SLA hours for MEDIUM priority complaints (5 days)"),
    ("sla_low_hours", "168", "Default SLA hours for LOW priority complaints (7 days)"),
    ("auto_escalation_enabled", "true", "Allow automated SLA breach sweep escalation"),
    ("max_upload_mb", "10", "Maximum upload size per evidence file in MB"),
    ("support_email", "helpdesk@civicledger.edu", "Civic support desk email"),
    ("escalation_grace_hours", "0", "Additional grace hours before SLA breach flagging"),
]


def ensure_seed_data(ai_engine, blockchain_service, include_demo: bool = True):
    """Seed reference metadata (departments/categories/settings) and, only in dev/test, demo accounts & samples."""
    with session_scope() as session:
        if session.query(Department).count() == 0:
            for code, name, desc, sla, email in SAMPLE_DEPARTMENTS:
                session.add(
                    Department(
                        code=code,
                        name=name,
                        description=desc,
                        default_sla_hours=sla,
                        contact_email=email,
                    )
                )
            session.flush()

        dept_by_code = {d.code: d for d in session.query(Department).all()}

        if session.query(ComplaintCategory).count() == 0:
            for cat_name, meta in CATEGORY_DEPARTMENT_MAP.items():
                dept = dept_by_code.get(meta["department_code"])
                session.add(
                    ComplaintCategory(
                        name=cat_name,
                        description=f"Municipal grievances related to {cat_name}",
                        default_department_id=dept.id if dept else None,
                        default_sla_hours=meta["default_sla_hours"],
                        is_active=True,
                    )
                )
            session.flush()

        if session.query(SystemSetting).count() == 0:
            for k, v, desc in DEFAULT_SETTINGS:
                session.add(SystemSetting(setting_key=k, setting_value=v, description=desc))
            session.flush()

        if not include_demo:
            return

        if session.query(User).count() == 0:
            users = [
                User(
                    full_name="Dr. Meera Kulkarni (Super Admin)",
                    email="admin@civicledger.edu",
                    phone="+91-9820010001",
                    password_hash=hash_password("Admin@1234"),
                    role="admin",
                    city="Mumbai",
                    ward_number="HQ",
                ),
                User(
                    full_name="Rohan Deshmukh (Civic Auditor)",
                    email="auditor@civicledger.edu",
                    phone="+91-9820010002",
                    password_hash=hash_password("Auditor@1234"),
                    role="auditor",
                    city="Mumbai",
                    ward_number="HQ",
                ),
                User(
                    full_name="Vikram Patil (Water Officer)",
                    email="officer.water@civicledger.edu",
                    phone="+91-9820010003",
                    password_hash=hash_password("Officer@1234"),
                    role="officer",
                    department_id=dept_by_code["DEPT-WATER"].id,
                    city="Vasai-Virar",
                    ward_number="Ward-12",
                ),
                User(
                    full_name="Sneha Joshi (Roads Officer)",
                    email="officer.roads@civicledger.edu",
                    phone="+91-9820010004",
                    password_hash=hash_password("Officer@1234"),
                    role="officer",
                    department_id=dept_by_code["DEPT-ROADS"].id,
                    city="Pune",
                    ward_number="Ward-05",
                ),
                User(
                    full_name="Arjun Verma (Electricity Officer)",
                    email="officer.power@civicledger.edu",
                    phone="+91-9820010005",
                    password_hash=hash_password("Officer@1234"),
                    role="officer",
                    department_id=dept_by_code["DEPT-POWER"].id,
                    city="Bengaluru",
                    ward_number="Ward-22",
                ),
                User(
                    full_name="Kavita Iyer (Sanitation Officer)",
                    email="officer.waste@civicledger.edu",
                    phone="+91-9820010006",
                    password_hash=hash_password("Officer@1234"),
                    role="officer",
                    department_id=dept_by_code["DEPT-WASTE"].id,
                    city="Chennai",
                    ward_number="Ward-08",
                ),
                User(
                    full_name="Aarav Sharma",
                    email="aarav.sharma@civicledger.edu",
                    phone="+91-9820020001",
                    password_hash=hash_password("Citizen@1234"),
                    role="citizen",
                    city="Vasai-Virar",
                    ward_number="Ward-12",
                ),
                User(
                    full_name="Priya Nair",
                    email="priya.nair@civicledger.edu",
                    phone="+91-9820020002",
                    password_hash=hash_password("Citizen@1234"),
                    role="citizen",
                    city="Pune",
                    ward_number="Ward-05",
                ),
            ]
            session.add_all(users)
            session.flush()
            off_idx = 1
            for u in users:
                if u.role == "citizen":
                    session.add(
                        CitizenProfile(
                            user_id=u.id,
                            ward_number=u.ward_number,
                            city=u.city,
                            preferred_language="en",
                        )
                    )
                elif u.role == "officer":
                    session.add(
                        OfficerProfile(
                            user_id=u.id,
                            employee_code=f"CLG-OFF-2026-{off_idx:03d}",
                            designation="Municipal Field Officer",
                            department_id=u.department_id,
                            max_active_cases=25,
                        )
                    )
                    off_idx += 1
            session.flush()

        if session.query(Complaint).count() == 0:
            bc_status = blockchain_service.get_status()
            if not bc_status.get("connected"):
                return

            aarav = session.query(User).filter(User.email == "aarav.sharma@civicledger.edu").first()
            priya = session.query(User).filter(User.email == "priya.nair@civicledger.edu").first()
            water_off = session.query(User).filter(User.email == "officer.water@civicledger.edu").first()
            roads_off = session.query(User).filter(User.email == "officer.roads@civicledger.edu").first()
            power_off = session.query(User).filter(User.email == "officer.power@civicledger.edu").first()

            now = datetime.now(timezone.utc).replace(tzinfo=None)
            samples = [
                {
                    "tracking_code": "CLG-2026-100101",
                    "citizen": aarav,
                    "officer": water_off,
                    "title": "Burst main drinking water pipeline near Ambadi Road",
                    "description": "Main 12-inch municipal drinking water supply pipeline burst early morning causing heavy water wastage and low pressure across Ward 12.",
                    "location": "Ambadi Road, Near Railway Station West",
                    "ward": "Ward-12",
                    "city": "Vasai-Virar",
                    "state": "Maharashtra",
                    "pincode": "401202",
                    "latitude": 19.3839,
                    "longitude": 72.8311,
                    "created_offset_hours": 30,
                    "target_status": "resolved",
                    "remarks": "Broken flange replaced and pressure tested; normal water supply restored.",
                },
                {
                    "tracking_code": "CLG-2026-100102",
                    "citizen": priya,
                    "officer": roads_off,
                    "title": "Deep pothole cluster outside Sinhagad College gate",
                    "description": "Multiple deep asphalt potholes filled with rainwater are causing two-wheeler skids during peak morning traffic.",
                    "location": "Vadgaon Budruk Main Road",
                    "ward": "Ward-05",
                    "city": "Pune",
                    "state": "Maharashtra",
                    "pincode": "411041",
                    "latitude": 18.4636,
                    "longitude": 73.8355,
                    "created_offset_hours": 18,
                    "target_status": "in_progress",
                    "remarks": "Cold-mix asphalt repair crew dispatched and barricades placed.",
                },
                {
                    "tracking_code": "CLG-2026-100103",
                    "citizen": aarav,
                    "officer": power_off,
                    "title": "Live sparking feeder box near municipal school lane",
                    "description": "Open uncovered electricity feeder pillar box sparking intermittently beside school bus stop creating severe safety hazard.",
                    "location": "100 Feet Road, Evershine City",
                    "ward": "Ward-14",
                    "city": "Vasai-Virar",
                    "state": "Maharashtra",
                    "pincode": "401208",
                    "latitude": 19.3735,
                    "longitude": 72.8432,
                    "created_offset_hours": 15,
                    "target_status": "verified",
                    "remarks": "Emergency electrical inspector verified site hazard; shutdown scheduled.",
                },
                {
                    "tracking_code": "CLG-2026-100104",
                    "citizen": priya,
                    "officer": None,
                    "title": "Clogged stormwater drain causing waterlogging in Sector 3",
                    "description": "Roadside stormwater nallah choked with plastic silt causing knee-deep waterlogging outside primary health centre.",
                    "location": "Sector 3 Market Lane, Kothrud",
                    "ward": "Ward-09",
                    "city": "Pune",
                    "state": "Maharashtra",
                    "pincode": "411038",
                    "latitude": 18.5074,
                    "longitude": 73.8077,
                    "created_offset_hours": 40,
                    "target_status": "submitted",
                    "remarks": None,
                },
            ]

            for item in samples:
                ai_res = ai_engine.predict(
                    title=item["title"],
                    description=item["description"],
                    location_address=item["location"],
                )
                cat = ai_res["predicted_category"]
                pri = ai_res["predicted_priority"]
                dept_code = CATEGORY_DEPARTMENT_MAP.get(cat, {}).get("department_code", "DEPT-ROADS")
                dept = dept_by_code.get(dept_code) or next(iter(dept_by_code.values()))
                sla_hours = ai_res["recommended_sla_hours"]
                created_at = now - timedelta(hours=item["created_offset_hours"])
                sla_deadline = created_at + timedelta(hours=sla_hours)

                c_hash = compute_complaint_keccak_hash(
                    tracking_code=item["tracking_code"],
                    title=item["title"],
                    description=item["description"],
                    category=cat,
                    city=item["city"],
                    ward_number=item["ward"],
                    citizen_id=item["citizen"].id,
                    schema_version="clg-hash-v1",
                )

                receipt = blockchain_service.register_complaint(
                    complaint_hash_hex=c_hash,
                    tracking_code=item["tracking_code"],
                    category=cat,
                    priority=pri,
                    evidence_digest="",
                    sla_deadline_ts=int(sla_deadline.replace(tzinfo=timezone.utc).timestamp()),
                )

                comp = Complaint(
                    tracking_code=item["tracking_code"],
                    citizen_id=item["citizen"].id,
                    department_id=dept.id,
                    assigned_officer_id=item["officer"].id if item["officer"] else None,
                    assignment_status="accepted" if item["officer"] else "unassigned",
                    title=item["title"],
                    description=item["description"],
                    category=cat,
                    ai_predicted_category=cat,
                    ai_confidence=ai_res["confidence"],
                    priority=pri,
                    ai_priority_score=ai_res["urgency_score"],
                    status="submitted",
                    location_address=item["location"],
                    ward_number=item["ward"],
                    city=item["city"],
                    state=item["state"],
                    pincode=item["pincode"],
                    latitude=item["latitude"],
                    longitude=item["longitude"],
                    complaint_hash=c_hash,
                    hash_schema_version="clg-hash-v1",
                    blockchain_status="CONFIRMED",
                    on_chain_id=receipt["on_chain_id"],
                    on_chain_tx_hash=receipt["tx_hash"],
                    sla_hours=sla_hours,
                    sla_deadline=sla_deadline,
                    created_at=created_at,
                )
                session.add(comp)
                session.flush()
                if item["officer"]:
                    session.add(
                        ComplaintAssignment(
                            complaint_id=comp.id,
                            department_id=dept.id,
                            officer_id=item["officer"].id,
                            status="accepted",
                            remarks="Auto-routed on initial registration.",
                            responded_at=created_at,
                            created_at=created_at,
                        )
                    )

                session.add(
                    ComplaintStatusHistory(
                        complaint_id=comp.id,
                        actor_id=item["citizen"].id,
                        old_status=None,
                        new_status="submitted",
                        remarks=f"Complaint registered and routed to {dept.name}.",
                        remark_digest=compute_text_digest("INITIAL_SUBMISSION"),
                        on_chain_tx_hash=receipt["tx_hash"],
                        block_number=receipt["block_number"],
                        created_at=created_at,
                    )
                )
                session.add(
                    BlockchainTransaction(
                        complaint_id=comp.id,
                        tx_type="REGISTER_COMPLAINT",
                        tx_hash=receipt["tx_hash"],
                        block_number=receipt["block_number"],
                        gas_used=receipt["gas_used"],
                        contract_address=receipt["contract_address"],
                        chain_id=receipt["chain_id"],
                        status="confirmed",
                        payload_hash=c_hash,
                        created_at=created_at,
                    )
                )
                session.add(
                    AIPrediction(
                        complaint_id=comp.id,
                        predicted_category=cat,
                        confidence=ai_res["confidence"],
                        predicted_priority=pri,
                        urgency_score=ai_res["urgency_score"],
                        summary=ai_res.get("summary"),
                        prediction_method=ai_res.get("prediction_method", "local_ml_tfidf_model"),
                        priority_explanation_json=json.dumps(ai_res.get("priority_explanation", [])),
                        top_keywords_json=json.dumps(ai_res["top_keywords"]),
                        duplicate_candidates_json=json.dumps([]),
                        model_version=ai_res["model_version"],
                    )
                )

                if item["target_status"] != "submitted" and item["remarks"]:
                    rem_digest = compute_text_digest(item["remarks"])
                    upd_receipt = blockchain_service.update_status(
                        on_chain_id=comp.on_chain_id,
                        new_status=item["target_status"],
                        remark_digest=rem_digest,
                        resolution_evidence_digest="",
                    )
                    comp.status = item["target_status"]
                    if item["target_status"] == "resolved":
                        comp.resolved_at = created_at + timedelta(hours=6)

                    session.add(
                        ComplaintStatusHistory(
                            complaint_id=comp.id,
                            actor_id=item["officer"].id if item["officer"] else item["citizen"].id,
                            old_status="submitted",
                            new_status=item["target_status"],
                            remarks=item["remarks"],
                            remark_digest=rem_digest,
                            on_chain_tx_hash=upd_receipt["tx_hash"],
                            block_number=upd_receipt["block_number"],
                        )
                    )
                    session.add(
                        BlockchainTransaction(
                            complaint_id=comp.id,
                            tx_type="STATUS_UPDATE",
                            tx_hash=upd_receipt["tx_hash"],
                            block_number=upd_receipt["block_number"],
                            gas_used=upd_receipt["gas_used"],
                            contract_address=upd_receipt["contract_address"],
                            chain_id=upd_receipt["chain_id"],
                            status="confirmed",
                            payload_hash=rem_digest,
                        )
                    )
                session.add(
                    Notification(
                        user_id=item["citizen"].id,
                        complaint_id=comp.id,
                        channel="in_app",
                        subject=f"Tracking Active: {comp.tracking_code}",
                        message=f"Complaint '{comp.title}' anchored on-chain (ID #{comp.on_chain_id}).",
                    )
                )
