# Katib LocalDev Startup Script
# -----------------------------------------------------------------------------
# 1) Load configuration: parses LocalDev/local-dev.env
# 2) Locate python and verify deps
# 3) Build env hashables per service
# 4) Launch every service in separate windows
# -----------------------------------------------------------------------------

$ErrorActionPreference = "Stop"
$RepoRoot = Split-Path -Parent $PSScriptRoot

Write-Host "Starting Katib Local Development Environment..." -ForegroundColor Cyan
Write-Host "-----------------------------------------------" -ForegroundColor Cyan

# 1) Load configuration
$EnvFile = "$RepoRoot\LocalDev\local-dev.env"
$EnvVars = @{}

if (Test-Path $EnvFile) {
    Write-Host "[1/4] Loading configuration from local-dev.env..." -ForegroundColor Yellow
    Get-Content $EnvFile | Where-Object { $_ -match '^[^#]' -and $_ -match '=' } | ForEach-Object {
        $name, $value = $_ -split '=', 2
        $EnvVars[$name.Trim()] = $value.Trim()
    }
} else {
    Write-Warning "local-dev.env not found at $EnvFile"
}

# 2) Locate python and verify deps
Write-Host "[2/4] Locating Python virtual environment..." -ForegroundColor Yellow
$VenvPath = if (Test-Path "$RepoRoot\.venv-win") { "$RepoRoot\.venv-win" } else { "$RepoRoot\.venv" }

if (-not (Test-Path "$VenvPath\Scripts\python.exe")) {
    Write-Error "Virtual environment not found. Please run 'py -3.13 -m venv .venv-win'"
    exit 1
}

$PythonExe = "$VenvPath\Scripts\python.exe"
Write-Host "      Found Python at $PythonExe" -ForegroundColor DarkGray

# 3) Build env hashables per service
Write-Host "[3/4] Building environment hashables..." -ForegroundColor Yellow
$KatibEnv = @{}
foreach ($key in $EnvVars.Keys) {
    $KatibEnv[$key] = $EnvVars[$key]
}

# Apply environment variables to the current process so new windows inherit them
foreach ($key in $KatibEnv.Keys) {
    [Environment]::SetEnvironmentVariable($key, $KatibEnv[$key], "Process")
}

$NotesEnabled = $KatibEnv["KATIB_NOTES_ENABLED"]
$AllowUncalibrated = $KatibEnv["KATIB_NOTES_ALLOW_UNCALIBRATED"]
Write-Host "      Notes enabled: $NotesEnabled" -ForegroundColor DarkGray
if ($AllowUncalibrated -eq "True") {
    Write-Warning "Notes are using local uncalibrated mode. Uncertain references will be flagged."
}

# 4) Launch every service in separate windows
Write-Host "[4/4] Launching Katib service in a new window..." -ForegroundColor Yellow

$KatibDir = "$RepoRoot\Katib"
$LaunchArgs = "-NoExit -Command `"& { `$env:PYTHONPATH='$RepoRoot'; cd '$KatibDir'; & '$VenvPath\Scripts\Activate.ps1'; uvicorn katib.main:app --host 0.0.0.0 --port 8000 --reload }`""

Start-Process powershell.exe -ArgumentList $LaunchArgs -WindowStyle Normal

Write-Host "All services launched successfully!" -ForegroundColor Green
