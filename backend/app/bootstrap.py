"""Idempotent production bootstrap helpers driven exclusively by environment variables."""
import os

from .db import session_scope
from .models import OfficerProfile, User
from .security import hash_password, sanitize_text


def bootstrap_admin_from_env() -> bool:
    """Create initial Super Admin on fresh cloud DB when BOOTSTRAP_ADMIN_EMAIL/PASSWORD are configured."""
    email = sanitize_text(os.getenv("BOOTSTRAP_ADMIN_EMAIL", ""), 160).lower()
    password = os.getenv("BOOTSTRAP_ADMIN_PASSWORD", "").strip()
    if not email or not password:
        return False

    full_name = sanitize_text(os.getenv("BOOTSTRAP_ADMIN_NAME", ""), 120) or "Platform Super Admin"
    city = sanitize_text(os.getenv("BOOTSTRAP_ADMIN_CITY", ""), 80) or "Municipal HQ"

    with session_scope() as session:
        existing = session.query(User).filter(User.email == email).first()
        if existing:
            return False
        user = User(
            full_name=full_name,
            email=email,
            phone=None,
            password_hash=hash_password(password),
            role="admin",
            ward_number="HQ",
            city=city,
            is_active=True,
        )
        session.add(user)
        session.flush()
        session.add(
            OfficerProfile(
                user_id=user.id,
                employee_code=f"ADMIN-{user.id}",
                designation="Platform Super Administrator",
                max_active_cases=100,
            )
        )
        return True
