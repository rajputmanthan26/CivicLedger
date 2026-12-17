# CivicLedger Free ($0) Cloud Deployment Guide — Vercel + Render

Deploy CivicLedger online with **zero paid plans** using:
- **GitHub** (Free repository)
- **TiDB Cloud Starter / Serverless** *or* **Aiven Free MySQL 8** (Free MySQL 8.0+ database; TiDB Serverless requires no credit card)
- **Render** (Free Web Service for Flask REST API, AI & Web3 backend)
- **Vercel** (Free Hobby Plan for React + Vite frontend)
- **Ethereum Sepolia Testnet** (Free testnet RPC + faucet ETH) + optional **Pinata IPFS Free Tier** (persistent uploaded files)

---

## Why Each Component Is Configured This Way
1. **Free Database (`mysql+pymysql://` with TLS)**:
   - Render's free PostgreSQL expires after 30 days and CivicLedger enforces strict MySQL 8.0 in production (`REQUIRE_MYSQL=true`).
   - Use **TiDB Cloud Starter (Free, MySQL 8.0 compatible, no credit card)** or **Aiven Free MySQL 8**.
   - CivicLedger automatically normalizes `mysql://...` links, strips incompatible `?ssl-mode=REQUIRED` query args for PyMySQL, and enables TLS via `certifi` (`MYSQL_SSL=true`).
2. **Free Render Web Service (`render.yaml`)**:
   - Render Free tier does not include an interactive Web Shell, so `render.yaml` runs `CIVICLEDGER_SKIP_CREATE_ALL=1 flask --app run:app db upgrade` in `startCommand` before starting Gunicorn (`--workers 1 --threads 4` to stay comfortably within Render Free's 512 MB RAM).
   - Setting `BOOTSTRAP_ADMIN_EMAIL` and `BOOTSTRAP_ADMIN_PASSWORD` creates your initial Super Admin automatically on first boot without touching code or opening a shell.
   - `backend/app/services/civicledger_abi.json` is committed so Render connects to `CONTRACT_ADDRESS` on Sepolia without needing Hardhat build artifacts.
3. **Free Vercel Frontend (`frontend/vercel.json`)**:
   - Includes SPA rewrites so QR links (`/public/verify/:code`), deep links, and page refreshes never return `404`.
   - Set `VITE_API_BASE_URL=https://<your-render-service>.onrender.com/api` in Vercel.
4. **Render Free Sleep & Ephemeral Disk Note**:
   - Render Free services spin down after ~15 minutes of inactivity (first wake request takes ~30–50s).
   - Local `backend/uploads/` resets on container restart. Configure free **Pinata IPFS (`PINATA_JWT`)** so uploaded complaint evidence redirects cleanly to IPFS after restarts.

---

## Step 1 — Push Repository to GitHub
Never commit `.env`, `*.db`, or private keys (`.gitignore` already excludes them).
```powershell
git branch -M main
git remote add origin https://github.com/<YOUR_USERNAME>/civicledger.git
git push -u origin main
```

---

## Step 2 — Create Free Cloud MySQL 8 Database (No Paid Plan)
Option A (**TiDB Cloud Starter — Free Forever, No Credit Card**):
1. Sign up at `tidbcloud.com` and create a free **Starter** cluster.
2. Create a database named `civicledger` (`CREATE DATABASE IF NOT EXISTS civicledger;`) and a SQL user password.
3. Copy the Python/PyMySQL connection details into a single `DATABASE_URL`:
   `mysql+pymysql://<USER>:<PASSWORD>@<HOST>:4000/civicledger?charset=utf8mb4`
   Keep `MYSQL_SSL=true`.

Option B (**Aiven Free MySQL 8**):
1. Create a Free MySQL 8 service on `aiven.io`.
2. Copy the Service URI (`mysql://avnadmin:...@...:.../defaultdb?ssl-mode=REQUIRED`) directly into `DATABASE_URL`.

---

## Step 3 — Deploy Backend on Render (Free Plan)
1. Go to `dashboard.render.com` -> **New +** -> **Blueprint** (or **Web Service**) and connect your GitHub repo (`render.yaml` is at the repo root!).
2. Fill in the prompt/Environment Variables:
   - `FLASK_ENV` = `production`
   - `REQUIRE_MYSQL` = `true`
   - `DB_ENGINE` = `mysql`
   - `ENABLE_DEMO_SEED` = `false`
   - `MYSQL_SSL` = `true`
   - `DATABASE_URL` = *(your TiDB or Aiven connection URI)*
   - `BOOTSTRAP_ADMIN_EMAIL` = *(your initial admin email)*
   - `BOOTSTRAP_ADMIN_PASSWORD` = *(strong password, 12+ chars)*
   - `CORS_ORIGINS` = `https://<your-vercel-app>.vercel.app` *(update right after Step 4)*
   - `FRONTEND_BASE_URL` = `https://<your-vercel-app>.vercel.app` *(update right after Step 4)*
3. Optional free integrations (can be added anytime):
   - **Sepolia Blockchain**: deploy `CivicLedger.sol` once from your PC (`npx hardhat run scripts/deploy.js --network sepolia`), then set `WEB3_RPC_URL`, `CONTRACT_ADDRESS`, and dedicated low-value testnet `DEPLOYER_PRIVATE_KEY` in Render.
   - **Pinata IPFS (Free 1 GB)**: set `PINATA_JWT` so uploaded images survive Render restarts.
   - **Gemini / OpenAI**: set `GEMINI_API_KEY` or `OPENAI_API_KEY` (otherwise offline ML/rule classifier runs free automatically).
4. Wait for Render deploy to turn **Live** and check `https://<your-render-service>.onrender.com/api/health`.

---

## Step 4 — Deploy Frontend on Vercel (Free Hobby Plan)
1. Go to `vercel.com/new` -> import your GitHub repo.
2. Configure Project Settings:
   - **Root Directory**: `frontend`
   - **Framework Preset**: `Vite`
   - **Build Command**: `npm run build`
   - **Output Directory**: `dist`
3. Add Environment Variable:
   - `VITE_API_BASE_URL` = `https://<your-render-service>.onrender.com/api`
4. Click **Deploy**.
5. Once Vercel gives you `https://<your-project>.vercel.app`, paste that exact URL back into Render's `CORS_ORIGINS` and `FRONTEND_BASE_URL` environment variables and redeploy Render once.
