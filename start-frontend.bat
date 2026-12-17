@echo off
setlocal enabledelayedexpansion
cd /d "%~dp0"

if exist "%~dp0.venv\Scripts\node.exe" (
    set "PATH=%~dp0.venv\Scripts;%PATH%"
)

where npm >nul 2>nul
if errorlevel 1 (
    echo [ERROR] npm / Node.js not found. Install Node.js 20+ from https://nodejs.org/
    exit /b 1
)

if not exist "%~dp0frontend\node_modules" (
    echo [ERROR] frontend\node_modules missing. Run: cd frontend ^&^& npm install
    exit /b 1
)

echo [CivicLedger] Starting React + Vite Frontend on http://127.0.0.1:5173 ...
cd /d "%~dp0frontend"
npm run dev -- --host 127.0.0.1 --port 5173
