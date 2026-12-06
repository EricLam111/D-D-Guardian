$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $MyInvocation.MyCommand.Path
$BackendDir = Join-Path $Root "backend"
$VenvPython = Join-Path $BackendDir ".venv\Scripts\python.exe"

if (-not (Test-Path $VenvPython)) {
    Write-Error "Backend venv not found at $VenvPython"
}

Push-Location $BackendDir
try {
    & $VenvPython -c "from app.db.seed import seed_database; seed_database(force_reset=True); print('Demo database reset & 5 Golden Cases seeded!')"
}
finally {
    Pop-Location
}
