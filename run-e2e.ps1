$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $MyInvocation.MyCommand.Path
$BackendDir = Join-Path $Root "backend"
$FrontendDir = Join-Path $Root "frontend"
$VenvPython = Join-Path $BackendDir ".venv\Scripts\python.exe"

$tmpDir = Join-Path $env:TEMP ("dd_guardian_e2e_" + [guid]::NewGuid().ToString("N"))
New-Item -ItemType Directory -Force -Path $tmpDir | Out-Null

$env:DATABASE_PATH = Join-Path $tmpDir "e2e.db"
$env:STORAGE_DIR = Join-Path $tmpDir "storage"
$env:NO_PROXY = "127.0.0.1,localhost"

$be = Start-Process -FilePath $VenvPython -ArgumentList "-m","uvicorn","app.main:app","--host","127.0.0.1","--port","8001" -WorkingDirectory $BackendDir -PassThru -WindowStyle Hidden
$fe = Start-Process -FilePath "cmd.exe" -ArgumentList "/c","npm run dev -- --host 127.0.0.1 --port 5174 --strictPort" -WorkingDirectory $FrontendDir -PassThru -WindowStyle Hidden

$exitCode = 1
try {
    Start-Sleep -Seconds 4
    Push-Location $FrontendDir
    try {
        & npm run e2e
        $exitCode = $LASTEXITCODE
    }
    finally {
        Pop-Location
    }
}
finally {
    if ($be -and -not $be.HasExited) {
        taskkill /PID $be.Id /T /F 2>$null | Out-Null
    }
    if ($fe -and -not $fe.HasExited) {
        taskkill /PID $fe.Id /T /F 2>$null | Out-Null
    }
    Start-Sleep -Milliseconds 500
    Remove-Item -Recurse -Force $tmpDir -ErrorAction SilentlyContinue
}

exit $exitCode
