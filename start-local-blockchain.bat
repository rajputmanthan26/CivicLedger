@echo off
setlocal enabledelayedexpansion
cd /d "%~dp0"

echo [CivicLedger] Checking Node.js / Hardhat prerequisites...
set "NODE_BIN="
if exist "%~dp0.venv\Scripts\node.exe" (
    set "PATH=%~dp0.venv\Scripts;%PATH%"
    set "NODE_BIN=%~dp0.venv\Scripts\node.exe"
) else (
    where node >nul 2>nul
    if errorlevel 1 (
        echo [ERROR] Node.js not found. Install Node.js 20+ from https://nodejs.org/ or create .venv with nodejs-wheel.
        exit /b 1
    )
)

if not exist "%~dp0blockchain\node_modules" (
    echo [ERROR] blockchain\node_modules missing. Run: cd blockchain ^&^& npm install
    exit /b 1
)

if not exist "%~dp0blockchain\.hardhat-cache\AppData" mkdir "%~dp0blockchain\.hardhat-cache\AppData"
if not exist "%~dp0blockchain\.hardhat-cache\LocalAppData" mkdir "%~dp0blockchain\.hardhat-cache\LocalAppData"
set "APPDATA=%~dp0blockchain\.hardhat-cache\AppData"
set "LOCALAPPDATA=%~dp0blockchain\.hardhat-cache\LocalAppData"

echo [CivicLedger] Starting Hardhat Local EVM node on http://127.0.0.1:8545 ...
cd /d "%~dp0blockchain"
npx hardhat node --hostname 127.0.0.1 --port 8545
