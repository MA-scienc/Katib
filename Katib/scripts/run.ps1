# Katib service runner
# Usage: .\scripts\run.ps1

$ErrorActionPreference = "Stop"

$ServiceRoot = Split-Path -Parent $PSScriptRoot
$VenvPath = if (Test-Path "$ServiceRoot\.venv-win") { "$ServiceRoot\.venv-win" } else { "$ServiceRoot\.venv" }

if (Test-Path "$VenvPath\Scripts\Activate.ps1") {
    & "$VenvPath\Scripts\Activate.ps1"
}

Write-Host "Starting Katib service..." -ForegroundColor Cyan
uvicorn katib.main:app --host 0.0.0.0 --port 8000 --reload
