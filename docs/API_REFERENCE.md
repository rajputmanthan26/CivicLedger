# CivicLedger REST API Reference

Base URL: `http://127.0.0.1:5000/api`

## System & Health
- `GET /health` — Live DB, EVM blockchain node, and AI engine health status
- `GET /system/integrations` — Status and required `.env` variables for MySQL, EVM, Pinata IPFS, and SMTP

## Authentication
- `POST /auth/register` — Register citizen account (`full_name`, `email`, `password`, `city`, `ward_number`)
- `POST /auth/login` — Authenticate and receive `access_token` + `refresh_token`
- `POST /auth/refresh` — Issue fresh `access_token` (requires refresh Bearer token)
- `GET /auth/me` — Current authenticated user profile
- `GET /auth/notifications` — List notifications and unread count
- `PATCH /auth/notifications/:id/read` — Mark notification as read

## Grievances & Evidence
- `GET /complaints` — Filterable/paginated public ledger (`status`, `category`, `priority`, `city`, `search`, `mine`, `department_id`, `page`, `per_page`)
- `GET /complaints/departments` — List active municipal departments
- `POST /complaints` — Submit grievance (JSON or `multipart/form-data` with `evidence` files) + real on-chain `registerComplaint`
- `GET /complaints/:tracking_code_or_id` — Full complaint dossier, history, evidences, AI metadata, and EVM transactions
- `POST /complaints/:id/upvote` — Upvote complaint once per user + on-chain `upvoteComplaint`
- `PATCH /complaints/:id/status` — (`officer`/`admin`) Transition status + optional resolution proof + on-chain `updateStatus`
- `POST /complaints/:id/escalate` — Escalate overdue/critical complaint + on-chain `escalateComplaint`
- `POST /complaints/:id/verify` — Live Keccak-256 tamper check against `CivicLedger.sol`
- `GET /complaints/evidence/:evidence_id/download` — Serve evidence file with `X-Evidence-SHA256` header

## AI/ML & Analytics
- `POST /ai/analyze` — Real-time category, priority, keyword, SLA, and duplicate detection preview
- `GET /ai/metrics` — Cross-validation accuracy, macro F1, vocabulary size, sample count
- `POST /ai/retrain` — (`admin`) Retrain model incorporating verified database records
- `GET /analytics/overview` — Real SQL KPI aggregations, department workload, and 14-day trend

## Blockchain & Admin
- `GET /blockchain/status` — EVM RPC chain ID, block height, deployed contract address
- `GET /blockchain/transactions` — Recent confirmed smart contract transactions
- `GET /blockchain/verify/:tracking_code` — Public independent smart contract verification
- `GET /admin/departments` / `POST /admin/departments` — List or create municipal departments
- `GET /admin/users` / `PATCH /admin/users/:id` — User & RBAC management
- `GET /admin/audit-logs` — Security audit log viewer
- `POST /admin/sla-sweep` — Auto-escalate overdue open complaints on-chain
