# CivicLedger Cybersecurity Architecture & Threat Model

## 1. Authentication & Access Control
- **Password Storage**: `bcrypt` with 12-round per-user random salt (`backend/app/security.py`).
- **Session Tokens**: Signed JWT access tokens (1h) + refresh tokens (7d) via `Flask-JWT-Extended`.
- **RBAC Matrix**:
  - `citizen`: Register, submit complaints, view public complaints & own private complaints, upvote, escalate own overdue complaints.
  - `officer`: Manage and resolve complaints scoped strictly to their assigned `department_id`.
  - `auditor`: Read-only access to all complaints, analytics, users, and audit logs; can trigger SLA sweeps and escalations.
  - `admin`: Full department/user/RBAC management, AI model retraining, SLA sweeps, and complaint transitions.

## 2. Input, File Upload & Network Hardening
- **Upload Validation**: Enforces file extension allowlist (`png`, `jpg`, `jpeg`, `webp`, `pdf`), server-side **magic-byte signature verification**, 10 MB size cap (`MAX_CONTENT_LENGTH`), and UUID-generated filenames (eliminating path traversal and spoofed MIME uploads).
- **Cryptographic Evidence Integrity**: Every uploaded file is hashed with `SHA-256`, stored with `X-Content-Type-Options: nosniff`, and anchored on-chain.
- **Database Tamper Detection**: Canonical complaint fields are Keccak-256 hashed and stored on `CivicLedger.sol`. `/api/complaints/<id>/verify` recomputes the hash live from DB rows and checks `verifyIntegrity()` on-chain, surfacing any unauthorized DB modification.
- **Rate Limiting & Headers**: `Flask-Limiter` protects `/api/auth/*` (`20 req/min`) and global API (`300 req/min`); responses enforce `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, and `Referrer-Policy`.
