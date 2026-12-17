import hashlib
import json
import re
import uuid
from functools import wraps
from pathlib import Path

import bcrypt
from flask import jsonify, request
from flask_jwt_extended import get_jwt, get_jwt_identity, verify_jwt_in_request
from web3 import Web3

from .models import AuditLog

ALLOWED_EXTENSIONS = {"png", "jpg", "jpeg", "webp", "pdf"}


def hash_password(plain_password: str) -> str:
    salt = bcrypt.gensalt(rounds=12)
    return bcrypt.hashpw(plain_password.encode("utf-8"), salt).decode("utf-8")


def verify_password(plain_password: str, password_hash: str) -> bool:
    try:
        return bcrypt.checkpw(plain_password.encode("utf-8"), password_hash.encode("utf-8"))
    except Exception:
        return False


def sanitize_text(value: str | None, max_len: int = 2000) -> str:
    if not value:
        return ""
    cleaned = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]", "", str(value)).strip()
    return cleaned[:max_len]


def compute_sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def compute_complaint_keccak_hash(
    tracking_code: str,
    title: str,
    description: str,
    category: str,
    city: str = "",
    ward_number: str = "",
    citizen_id: int = 0,
    schema_version: str = "clg-hash-v1",
) -> str:
    """Compute versioned canonical SHA-256 (32-byte hex) without exposing citizen PII."""
    opaque_citizen_ref = hashlib.sha256(f"civicledger-citizen:{citizen_id}".encode("utf-8")).hexdigest()
    if schema_version == "clg-hash-v1":
        canonical_obj = {
            "schema_version": "clg-hash-v1",
            "tracking_code": tracking_code,
            "title": title,
            "description": description,
            "category": category,
            "city": city or "",
            "ward_number": ward_number or "",
            "citizen_ref": opaque_citizen_ref,
        }
    else:
        raise ValueError(f"Unsupported hash schema version: {schema_version}")

    canonical = json.dumps(canonical_obj, sort_keys=True, separators=(",", ":"))
    return "0x" + hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def compute_text_digest(text: str) -> str:
    return "sha256:" + hashlib.sha256((text or "").encode("utf-8")).hexdigest()


def compute_citizen_hash(user_id: int, salt: str = "civicledger-upvote-v1") -> str:
    return Web3.to_hex(Web3.keccak(text=f"{salt}:{user_id}"))


def _detect_magic_mime(data: bytes, ext: str) -> str | None:
    if ext in ("jpg", "jpeg") and data.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if ext == "png" and data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if ext == "webp" and len(data) >= 12 and data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "image/webp"
    if ext == "pdf" and data.startswith(b"%PDF-"):
        return "application/pdf"
    return None


def validate_and_save_upload(file_storage, upload_dir: Path, max_bytes: int) -> dict:
    """Validate extension, magic bytes, and size, then store safely with SHA-256."""
    if not file_storage or not file_storage.filename:
        raise ValueError("Empty file upload.")

    original_name = Path(file_storage.filename).name
    if "." not in original_name:
        raise ValueError("Uploaded file must have a valid extension.")

    ext = original_name.rsplit(".", 1)[1].lower()
    if ext not in ALLOWED_EXTENSIONS:
        raise ValueError(f"Unsupported file type '.{ext}'. Allowed: {', '.join(sorted(ALLOWED_EXTENSIONS))}.")

    data = file_storage.read()
    if not data:
        raise ValueError("Uploaded file is empty.")
    if len(data) > max_bytes:
        raise ValueError(f"File exceeds maximum allowed size of {max_bytes // (1024 * 1024)} MB.")

    mime_type = _detect_magic_mime(data, ext)
    if not mime_type:
        raise ValueError("File signature does not match declared file extension.")

    sha256_hash = compute_sha256_bytes(data)
    stored_filename = f"{uuid.uuid4().hex}.{ext}"
    upload_dir.mkdir(parents=True, exist_ok=True)
    target_path = upload_dir / stored_filename
    target_path.write_bytes(data)

    return {
        "original_filename": original_name[:255],
        "stored_filename": stored_filename,
        "mime_type": mime_type,
        "file_size_bytes": len(data),
        "sha256_hash": sha256_hash,
        "data": data,
    }


def role_required(*allowed_roles):
    def decorator(fn):
        @wraps(fn)
        def wrapper(*args, **kwargs):
            verify_jwt_in_request()
            claims = get_jwt()
            role = claims.get("role")
            if role not in allowed_roles:
                return jsonify({"error": "Forbidden: insufficient role permissions.", "required_roles": list(allowed_roles)}), 403
            return fn(*args, **kwargs)

        return wrapper

    return decorator


def current_user_id() -> int:
    return int(get_jwt_identity())


def record_audit_log(
    session,
    actor_id: int | None,
    actor_role: str | None,
    action: str,
    resource_type: str,
    resource_id: str | None = None,
    details: dict | None = None,
):
    ip = None
    ua = None
    try:
        raw_ip = request.headers.get("X-Forwarded-For", request.remote_addr)
        ip = (raw_ip or "")[:128] or None
        ua = (request.user_agent.string or "")[:255]
    except RuntimeError:
        pass

    log = AuditLog(
        actor_id=actor_id,
        actor_role=actor_role,
        action=action,
        resource_type=resource_type,
        resource_id=str(resource_id) if resource_id is not None else None,
        ip_address=ip,
        user_agent=ua,
        details_json=json.dumps(details or {}),
    )
    session.add(log)
