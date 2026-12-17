# CivicLedger System Architecture

## 1. High-Level Architecture

```
+-----------------------+      HTTPS / REST (JWT)     +-----------------------------+
|  React 18 + Vite UI   | --------------------------> |   Python Flask REST API     |
|  Tailwind + Recharts  |                             |  RBAC / Limiter / Security  |
+-----------------------+                             +--------------+--------------+
                                                                     |
              +------------------------------------------------------+-------------------------------------+
              |                                                      |                                     |
              v                                                      v                                     v
+-------------+--------------+                        +--------------+--------------+       +--------------+--------------+
|  SQLAlchemy ORM Layer      |                        |  AI/ML Grievance Engine     |       |  Web3.py EVM Bridge         |
|  MySQL 8.0 (Primary)       |                        |  TF-IDF + Calibrated SVC    |       |  Hardhat RPC / Sepolia      |
|  SQLite (Dev Fallback)     |                        |  Cosine Duplicate Detector  |       |  CivicLedger.sol Contract   |
+----------------------------+                        +-----------------------------+       +-----------------------------+
```

## 2. Smart Contract Specification (`CivicLedger.sol`)

- **Compiler**: Solidity `^0.8.20` (Paris EVM target, optimizer enabled, 200 runs)
- **Access Control**: `owner` + `authorizedOperators` mapping
- **State Machine (`ComplaintStatus`)**: `Submitted (0) -> Verified (1) -> Assigned (2) -> InProgress (3) -> Resolved (4) / Rejected (5) / Escalated (6)`. Closed states (`Resolved`, `Rejected`) cannot revert to active work except via `Escalated` for audit reopening.
- **Key Functions**:
  - `registerComplaint(complaintHash, trackingCode, category, priority, evidenceDigest, slaDeadline)`
  - `updateStatus(onChainId, newStatusRaw, remarkDigest, resolutionEvidenceDigest)`
  - `upvoteComplaint(onChainId, citizenHash)` (enforces single upvote per `citizenHash` on-chain)
  - `escalateComplaint(onChainId, reasonDigest)`
  - `verifyIntegrity(onChainId, expectedHash)`

## 3. Relational Schema (`database/schema.sql`)

10 normalized tables (`InnoDB`, `utf8mb4_unicode_ci`):
1. `departments` — Municipal service departments and default SLA hours
2. `users` — Citizens, department officers, auditors, administrators
3. `complaints` — Core grievance records, geolocation, SHA/Keccak hashes, SLA deadlines, on-chain pointers
4. `complaint_status_history` — Chronological state transitions with `remark_digest` and `on_chain_tx_hash`
5. `complaint_evidences` — Uploaded photo/PDF metadata, `sha256_hash`, and optional `ipfs_cid`
6. `complaint_upvotes` — Unique `(complaint_id, user_id)` citizen support records
7. `blockchain_transactions` — EVM receipt ledger (`tx_hash`, `block_number`, `gas_used`, `chain_id`)
8. `ai_predictions` — Predicted category, confidence, urgency score, top keywords, duplicate candidates
9. `audit_logs` — Security and governance action trail with IP and user-agent
10. `notifications` — In-app and SMTP email delivery tracking

## 4. AI/ML Pipeline (`backend/app/ml/engine.py`)

- **Category Classification**: `TfidfVectorizer(ngram_range=(1,2), sublinear_tf=True)` + `CalibratedClassifierCV(LinearSVC)` trained on 192 balanced Indian civic grievance samples across 8 departments.
- **Explainability**: Auxiliary `ComplementNB` log-likelihood weights surface top contributing keywords per prediction.
- **Priority & SLA Scoring**: Combines supervised priority classifier probabilities with deterministic life-safety hazard signal detection (`live wire`, `raw sewage`, `dengue`, `collapsed`, `hospital`, `school`, etc.).
- **Duplicate Detection**: TF-IDF cosine similarity against active database complaints (`>= 0.30` threshold).
