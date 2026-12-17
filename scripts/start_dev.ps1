# CivicLedger Local Development Launcher (Windows PowerShell)
$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
$VenvScripts = Join-Path $Root ".venv\Scripts"
$NodeExe = Join-Path $VenvScripts "node.exe"
$PythonExe = Join-Path $VenvScripts "python.exe"
$NpmExe = Join-Path $VenvScripts "npm.exe"

$env:PATH = "$VenvScripts;$env:PATH"
$HardhatCache = Join-Path $Root "blockchain\.hardhat-cache"
New-Item -ItemType Directory -Force -Path "$HardhatCache\AppData","$HardhatCache\LocalAppData" | Out-Null
$env:APPDATA = "$HardhatCache\AppData"
$env:LOCALAPPDATA = "$HardhatCache\LocalAppData"

Write-Host "[1/4] Starting Hardhat EVM Node on http://127.0.0.1:8545..." -ForegroundColor Cyan
$EvmProc = Start-Process -FilePath $NodeExe -ArgumentList "node_modules\hardhat\internal\cli\cli.js","node","--port","8545" -WorkingDirectory (Join-Path $Root "blockchain") -PassThru

for ($i = 0; $i -lt 30; $i++) {
    Start-Sleep -Milliseconds 500
    if ((Test-NetConnection -ComputerName 127.0.0.1 -Port 8545 -WarningAction SilentlyContinue).TcpTestSucceeded) {
        break
    }
}

Write-Host "[2/4] Deploying CivicLedger.sol to local EVM..." -ForegroundColor Cyan
Push-Location (Join-Path $Root "blockchain")
& $NodeExe "node_modules\hardhat\internal\cli\cli.js" run scripts/deploy.js --network localhost
Pop-Location

Write-Host "[3/4] Starting Flask API on http://127.0.0.1:5000..." -ForegroundColor Cyan
$ApiProc = Start-Process -FilePath $PythonExe -ArgumentList "run.py" -WorkingDirectory (Join-Path $Root "backend") -PassThru

Write-Host "[4/4] Starting React Vite Dev Server on http://127.0.0.1:5173..." -ForegroundColor Cyan
$WebProc = Start-Process -FilePath $NpmExe -ArgumentList "run","dev" -WorkingDirectory (Join-Path $Root "frontend") -PassThru

Write-Host "CivicLedger is running!" -ForegroundColor Green
Write-Host "  Frontend: http://127.0.0.1:5173"
Write-Host "  Flask API: http://127.0.0.1:5000/api/health"
Write-Host "  EVM RPC:   http://127.0.0.1:8545"
Write-Host "Press Ctrl+C or close child windows to stop."
Wait-Process -Id $ApiProc.Id, $WebProc.Id, $EvmProc.Id
