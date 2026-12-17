@echo off
setlocal enabledelayedexpansion
cd /d "%~dp0"

if not exist "%~dp0.venv\Scripts\pytest.exe" (
    echo [ERROR] .venv or pytest missing. Run: python -m venv .venv ^&^& .venv\Scripts\pip install -r backend\requirements.txt
    exit /b 1
)

set "PATH=%~dp0.venv\Scripts;%PATH%"
if not exist "%~dp0blockchain\.hardhat-cache\AppData" mkdir "%~dp0blockchain\.hardhat-cache\AppData"
if not exist "%~dp0blockchain\.hardhat-cache\LocalAppData" mkdir "%~dp0blockchain\.hardhat-cache\LocalAppData"
set "APPDATA=%~dp0blockchain\.hardhat-cache\AppData"
set "LOCALAPPDATA=%~dp0blockchain\.hardhat-cache\LocalAppData"

echo [1/3] Running Solidity Smart Contract Tests (Hardhat)...
pushd "%~dp0blockchain"
call npx hardhat test
if errorlevel 1 (
    popd
    exit /b 1
)
popd

echo [2/3] Verifying React Frontend Production Build (Vite)...
pushd "%~dp0frontend"
call npm run build
if errorlevel 1 (
    popd
    exit /b 1
)
popd

echo [3/3] Running Backend, Database, AI and End-to-End Blockchain Tests (Pytest)...
pytest tests -v
exit /b %ERRORLEVEL%
