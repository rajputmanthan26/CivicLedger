# CivicLedger Database ER Diagram (MySQL 8.0+ InnoDB)

Normalized relational schema across the 16 core tables defined in [`database/schema.sql`](file:///d:/classes%20websites/civicledger/database/schema.sql) and SQLAlchemy models in [`backend/app/models.py`](file:///d:/classes%20websites/civicledger/backend/app/models.py).

```mermaid
erDiagram
    departments ||--o{ users : employs
    departments ||--o{ complaint_categories : owns_default
    departments ||--o{ complaints : handles
    departments ||--o{ officer_profiles : scopes
    departments ||--o{ complaint_assignments : routes

    users ||--o| citizen_profiles : has_profile
    users ||--o| officer_profiles : has_officer_profile
    users ||--o{ complaints : files_as_citizen
    users ||--o{ complaints : assigned_officer
    users ||--o{ complaint_assignments : assigned_to_or_by
    users ||--o{ complaint_status_history : acts_on
    users ||--o{ complaint_evidence : uploads
    users ||--o{ complaint_feedback : submits
    users ||--o{ notifications : receives
    users ||--o{ audit_logs : audited

    complaints ||--o{ complaint_assignments : assignment_log
    complaints ||--o{ complaint_status_history : workflow_history
    complaints ||--o{ complaint_evidence : stores_refs
    complaints ||--o| complaint_feedback : receives_rating
    complaints ||--o{ notifications : triggers
    complaints ||--o{ blockchain_records : anchors
    complaints ||--o{ blockchain_transaction_outbox : queues_retry
    complaints ||--o{ escalation_records : escalates

    users {
        bigint id PK
        varchar email UK
        varchar password_hash
        enum role
        bigint department_id FK
    }
    citizen_profiles {
        bigint id PK
        bigint user_id FK
        varchar ward_number
        varchar city
        enum preferred_language
    }
    officer_profiles {
        bigint id PK
        bigint user_id FK
        varchar employee_code UK
        varchar designation
        bigint department_id FK
    }
    departments {
        bigint id PK
        varchar code UK
        varchar name UK
        int default_sla_hours
    }
    complaint_categories {
        bigint id PK
        varchar name UK
        bigint default_department_id FK
        int default_sla_hours
    }
    complaints {
        bigint id PK
        varchar tracking_code UK
        bigint citizen_id FK
        bigint department_id FK
        bigint assigned_officer_id FK
        char complaint_hash
        varchar hash_schema_version
        enum blockchain_status
        tinyint share_exact_location
        enum status
    }
    complaint_assignments {
        bigint id PK
        bigint complaint_id FK
        bigint department_id FK
        bigint officer_id FK
        enum status
    }
    complaint_status_history {
        bigint id PK
        bigint complaint_id FK
        bigint actor_id FK
        varchar old_status
        varchar new_status
        char remark_digest
    }
    complaint_evidence {
        bigint id PK
        bigint complaint_id FK
        varchar stored_filename UK
        char sha256_hash
        varchar ipfs_cid
    }
    complaint_feedback {
        bigint id PK
        bigint complaint_id FK
        bigint citizen_id FK
        tinyint rating
    }
    blockchain_records {
        bigint id PK
        bigint complaint_id FK
        char tx_hash
        bigint block_number
        bigint chain_id
    }
    blockchain_transaction_outbox {
        bigint id PK
        bigint complaint_id FK
        varchar operation_type
        enum status
        int attempts
    }
    escalation_records {
        bigint id PK
        bigint complaint_id FK
        int level
        varchar triggered_by
    }
    notifications {
        bigint id PK
        bigint user_id FK
        bigint complaint_id FK
        tinyint is_read
    }
    audit_logs {
        bigint id PK
        bigint actor_id FK
        varchar action
    }
    system_settings {
        varchar setting_key PK
        varchar setting_value
    }
```

## Notes on Storage & Security
- **Passwords**: Hashed with `bcrypt` (`rounds=12`) before storage; never stored or logged in plain text.
- **Evidence Files**: Stored on local content-addressed storage (`UPLOAD_DIR`) or optional Pinata IPFS CIDs. Only metadata, SHA-256 digests, and filenames/CIDs are stored in `complaint_evidence` — raw binary images are never placed in text database fields.
- **Public Blockchain Minimization**: `CivicLedger.sol` receives only `tracking_code`, salted `citizen_ref`, `clg-hash-v1` SHA-256 digest, status enums, and SLA timestamps.
