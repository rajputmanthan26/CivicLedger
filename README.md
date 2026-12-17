# CivicLedger — Blockchain-Based Smart Complaint & Public Grievance Management System

> **Independent Academic Prototype Notice:** CivicLedger is an independent Indian e-governance academic prototype built to demonstrate transparency, accountability, traceability, secure complaint management, and blockchain-based record integrity. It does **not** claim ownership, endorsement, authorization, or integration with the Government of India or any official municipal authority.

## Complete Technology Stack

- **Frontend**: React.js 18, Vite, JavaScript, Tailwind CSS, Framer Motion, Lucide React, Recharts, React Router, Axios, React Hook Form, Zod validation, Leaflet & React Leaflet, Ethers.js
- **Backend**: Python 3.13, Flask, Flask-SQLAlchemy, Flask-Migrate (Alembic), Flask-JWT-Extended, Flask-CORS, Flask-Limiter, Marshmallow validation, Flasgger (Swagger / OpenAPI 3.0 at `/api/docs/`), Web3.py
- **Database**: MySQL 8.0+ relational schema (`database/schema.sql`) with SQLAlchemy ORM, foreign keys, composite indices, and Alembic migrations (plus clearly labelled local SQLite dev fallback when MySQL credentials are unconfigured)
- **Blockchain**: Solidity `^0.8.20`, OpenZeppelin `AccessControl`, Hardhat, Ethereum Sepolia / Local EVM (`31337`), Web3.py, Ethers.js
- **AI / NLP**: Hybrid AI engine supporting OpenAI/Gemini API classification & summarization when configured, plus offline `scikit-learn` TF-IDF + Calibrated LinearSVC + rule-based fallback, Haversine geo-proximity + cosine text duplicate detection, priority suggestion, and executive summary generation

## Windows 11 Setup & Execution Guide

### Prerequisites
- **Python 3.11 – 3.13** (`python --version`)
- **Node.js 20+ & npm** (`node --version`, `npm --version` — or bundled `nodejs-wheel` inside `.venv`)
- **MySQL 8.0+** (Optional for local demo: CivicLedger automatically runs on SQLite development fallback until `MYSQL_PASSWORD` / `DATABASE_URL` are supplied)
- **Git**

### 1. Python Virtual Environment Setup
```powershell
cd "d:\classes websites\civicledger"
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r backend\requirements.txt
```

### 2. Node.js Dependency Installation (Smart Contracts & Frontend)
```powershell
cd "d:\classes websites\civicledger\blockchain"
npm install

cd "d:\classes websites\civicledger\frontend"
npm install
```

### 3. MySQL 8.0 Database Creation (Optional Production Setup)
```sql
CREATE DATABASE civicledger CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
CREATE USER 'civicledger'@'localhost' IDENTIFIED BY 'YOUR_STRONG_PASSWORD';
GRANT ALL PRIVILEGES ON civicledger.* TO 'civicledger'@'localhost';
FLUSH PRIVILEGES;
```

### 4. Environment Configuration
```powershell
copy .env.example .env
```
Edit `.env` to configure `MYSQL_PASSWORD` / `DATABASE_URL`, `SEPOLIA_RPC_URL`, `DEPLOYER_PRIVATE_KEY`, `OPENAI_API_KEY` / `GEMINI_API_KEY`, `PINATA_JWT`, and `SMTP_*` credentials as needed.

### 5. Smart Contract Compilation, Local Testing & Sepolia Deployment
```powershell
cd "d:\classes websites\civicledger\blockchain"
npx hardhat compile
npx hardhat test
# Optional Sepolia deployment (after configuring SEPOLIA_RPC_URL + DEPLOYER_PRIVATE_KEY in .env):
npx hardhat run scripts\deploy.js --network sepolia
```

### 6. Quick Start With Windows Batch Scripts (3 Terminals)
Run from the project root in separate Command Prompt / PowerShell windows:
1. `start-local-blockchain.bat` — Starts Hardhat local EVM on `http://127.0.0.1:8545`
2. `start-backend.bat` — Deploys `CivicLedger.sol`, applies Alembic migrations (`flask db upgrade`), starts Flask on `http://127.0.0.1:5000`
3. `start-frontend.bat` — Starts Vite React portal on `http://127.0.0.1:5173`

Or run `run-tests.bat` to execute Hardhat unit tests, Vite production build validation, and the full `pytest` end-to-end suite in one command.

## Academic Evaluator Accounts (Seeded Automatically)

| Role | Email | Password |
| :--- | :--- | :--- |
| Citizen | `aarav.sharma@civicledger.edu` | `Citizen@1234` |
| Water Officer | `officer.water@civicledger.edu` | `Officer@1234` |
| Roads Officer | `officer.roads@civicledger.edu` | `Officer@1234` |
| Civic Auditor | `auditor@civicledger.edu` | `Auditor@1234` |
| System Admin | `admin@civicledger.edu` | `Admin@1234` |

## Optional External Credentials (`.env`)

Until credentials are supplied, all optional services operate cleanly with a clearly labelled `Setup Required` state in `/api/system/integrations` and the Admin Console:
- **MySQL 8.0**: `DB_ENGINE=mysql`, `MYSQL_HOST`, `MYSQL_PORT`, `MYSQL_USER`, `MYSQL_PASSWORD`, `MYSQL_DATABASE` (or `DATABASE_URL`).
- **Ethereum Sepolia**: `SEPOLIA_RPC_URL`, `WEB3_RPC_URL`, `DEPLOYER_PRIVATE_KEY`, `CONTRACT_ADDRESS`.
- **AI Provider (OpenAI / Gemini)**: `AI_PROVIDER`, `OPENAI_API_KEY`, `GEMINI_API_KEY` (offline ML + rule fallback runs automatically when unset).
- **IPFS Pinata**: `PINATA_JWT` (local SHA-256 content-addressed storage runs when unset).
- **SMTP Email**: `SMTP_HOST`, `SMTP_PORT`, `SMTP_USER`, `SMTP_PASSWORD` (in-app notifications remain active when unset).

## Running Automated Tests

```powershell
# All-in-one Windows suite:
.\run-tests.bat
```

## Documentation
- Interactive Swagger / OpenAPI UI: `/api/docs/` (`/api/openapi.json`)
- [System Architecture](docs/ARCHITECTURE.md)
- [Database ER Diagram](docs/ER_DIAGRAM.md)
- [Blockchain & Smart Contract Guide](docs/BLOCKCHAIN.md)
- [Cybersecurity & Threat Model](docs/SECURITY.md)
- [Privacy Policy & Data Retention](docs/PRIVACY_AND_RETENTION.md)
- [REST API Reference](docs/API_REFERENCE.md)
