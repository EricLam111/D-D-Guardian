$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $MyInvocation.MyCommand.Path
$BackendDir = Join-Path $Root "backend"
$FrontendDir = Join-Path $Root "frontend"
$VenvPython = Join-Path $BackendDir ".venv\Scripts\python.exe"

if (-not (Test-Path $VenvPython)) {
    Write-Error "Backend venv not found at $VenvPython"
}

$env:NO_PROXY = "127.0.0.1,localhost"

Write-Host "Starting D&D Guardian (:8001 / :5174)..." -ForegroundColor Cyan
$be = Start-Process -FilePath $VenvPython -ArgumentList "-m","uvicorn","app.main:app","--host","127.0.0.1","--port","8001" -WorkingDirectory $BackendDir -PassThru -WindowStyle Hidden
$fe = Start-Process -FilePath "cmd.exe" -ArgumentList "/c","npm run dev -- --host 127.0.0.1 --port 5174 --strictPort" -WorkingDirectory $FrontendDir -PassThru -WindowStyle Hidden

try {
    Start-Sleep -Seconds 3
    Write-Host ""
    Write-Host "D&D Guardian is running!" -ForegroundColor Green
    Write-Host "  Workbench      : http://127.0.0.1:5174"
    Write-Host "  Backend Swagger: http://127.0.0.1:8001/docs"
    Write-Host ""
    Write-Host "Press Ctrl+C to stop both servers." -ForegroundColor Yellow

    while ($true) {
        if ($be.HasExited -or $fe.HasExited) {
            Write-Warning "One of the servers exited unexpectedly."
            break
        }
        Start-Sleep -Seconds 2
    }
}
finally {
    if ($be -and -not $be.HasExited) {
        Stop-Process -Id $be.Id -Force -ErrorAction SilentlyContinue
    }
    if ($fe -and -not $fe.HasExited) {
        taskkill /PID $fe.Id /T /F 2>$null | Out-Null
    }
    Write-Host "Servers stopped." -ForegroundColor Gray
}
