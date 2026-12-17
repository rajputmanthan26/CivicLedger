# CivicLedger Privacy Policy & Data Retention Standard

**Status:** Independent Academic E-Governance Prototype (Not affiliated with the Government of India)

## 1. Purpose & Data Minimization
CivicLedger collects only the minimum fields required to process, route, verify, and audit civic grievances:
- **Account Data (`users`, `citizen_profiles`, `officer_profiles`)**: Name, email address, optional phone number, ward/city, role (`citizen`, `officer`, `auditor`, `admin`), and bcrypt-hashed credentials (`rounds=12`).
- **Complaint Data (`complaints`, `complaint_evidence`, `complaint_feedback`)**: Title, category, department, priority, ward/city, optional coordinates, uploaded file metadata + SHA-256 checksums, and satisfaction feedback.

## 2. Privacy Controls for Citizens
- **Public Visibility Toggle (`is_public`)**: Marking a complaint private hides it from public explorer searches, public QR verification, AI public duplicate suggestions, and unauthenticated evidence/PDF endpoints (`403 Forbidden`).
- **Exact Location Masking (`share_exact_location`)**: When disabled, public views replace street addresses with `Ward / City (Exact address hidden by citizen)` and round latitude/longitude to 2 decimal places (`~1 km` zone) while allowing assigned department staff to locate the defect.

## 3. Public Blockchain & QR Verification Privacy
- Neither Ethereum transactions (`CivicLedger.sol`) nor read-only QR verification pages (`/public/verify/<tracking_code>`, `/api/v1/public/verify/<id>`) expose citizen names, email addresses, phone numbers, home street addresses, or uploaded evidence images.
- Canonical record hashes (`clg-hash-v1`) use an opaque SHA-256 `citizen_ref` derived solely from an internal integer identifier.
- Public verification endpoints are strictly read-only (`GET`) and provide zero modification controls.

## 4. AI/ML Privacy Controls
- By default, CivicLedger executes offline using local `scikit-learn` TF-IDF models and deterministic priority rules.
- If an external LLM provider (`OPENAI_API_KEY` / `GEMINI_API_KEY`) is configured, `redact_pii()` scrubs email addresses, Indian phone numbers, and 12-digit ID numbers prior to prompt generation. Raw evidence images are never sent to external AI APIs.

## 5. Authentication, Access Control & Logging Hygiene
- Short-lived JWT access tokens + refresh tokens with DB-backed revocation (`revoked_tokens`) on logout.
- Strict server-side `@role_required(...)` enforcement; frontend-supplied role/user ID overrides are ignored.
- Passwords, JWT tokens, and raw file uploads are never written to application logs or audit log details.

## 6. Data Retention Policy (Academic Prototype)
- **Immutable Audit & Status Histories (`complaint_status_history`, `escalation_records`, `blockchain_records`, `audit_logs`)**: Retained for the lifetime of the prototype environment so integrity verification against smart contract logs remains valid.
- **Session Revocations (`revoked_tokens`)**: Retained until corresponding token expiry.
- **User Account Deactivation**: Administrators can deactivate accounts (`is_active=false`) without corrupting historical audit foreign keys.
