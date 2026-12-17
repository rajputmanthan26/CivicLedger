@echo off
setlocal enabledelayedexpansion
cd /d "%~dp0"

echo [CivicLedger] Checking Python virtual environment (.venv)...
if not exist "%~dp0.venv\Scripts\python.exe" (
    echo [ERROR] Python .venv not found at %~dp0.venv
    echo Run the following commands first:
    echo   python -m venv .venv
    echo   .venv\Scripts\pip install -r backend\requirements.txt
    exit /b 1
)

set "PATH=%~dp0.venv\Scripts;%PATH%"

where mysql >nul 2>nul
if errorlevel 1 (
    echo [INFO] MySQL CLI not detected in PATH ^(optional: install MySQL 8.0+ or configure DATABASE_URL in .env; SQLite dev fallback stays active^).
)

if not exist "%~dp0.env" (
    if exist "%~dp0.env.example" (
        echo [INFO] Copying .env.example to .env ^(SQLite fallback active until MySQL/Sepolia credentials are set^)
        copy "%~dp0.env.example" "%~dp0.env" >nul
    )
)

if exist "%~dp0blockchain\node_modules" (
    if not exist "%~dp0blockchain\.hardhat-cache\AppData" mkdir "%~dp0blockchain\.hardhat-cache\AppData"
    if not exist "%~dp0blockchain\.hardhat-cache\LocalAppData" mkdir "%~dp0blockchain\.hardhat-cache\LocalAppData"
    set "APPDATA=%~dp0blockchain\.hardhat-cache\AppData"
    set "LOCALAPPDATA=%~dp0blockchain\.hardhat-cache\LocalAppData"
    echo [CivicLedger] Attempting smart contract deploy to localhost ^(if Hardhat node is running^)...
    pushd "%~dp0blockchain"
    call npx hardhat run scripts\deploy.js --network localhost >nul 2>nul
    if errorlevel 1 (
        echo [WARN] Local Hardhat node not detected on 8545; backend will start cleanly and queue Outbox if offline.
    ) else (
        echo [OK] CivicLedger.sol deployed to local Hardhat EVM.
    )
    popd
)

echo [CivicLedger] Running Alembic database migrations...
cd /d "%~dp0backend"
set "FLASK_APP=run:app"
set "CIVICLEDGER_SKIP_CREATE_ALL=1"
flask db upgrade
set "CIVICLEDGER_SKIP_CREATE_ALL="

echo [CivicLedger] Starting Flask REST API on http://127.0.0.1:5000 ...
python run.py
