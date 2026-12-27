<#
.SYNOPSIS
    One-command local startup for Civitas & Three Witnesses (Windows PowerShell).
.DESCRIPTION
    Checks Python/Node dependencies, runs Civitas diagnostics, starts FastAPI (port 8000)
    with persistent SQLite storage (.civitas/civitas.db) and Vite frontend (port 5173).
#>
param(
    [switch]$DiagnosticsOnly,
    [int]$BackendPort = 8000,
    [int]$FrontendPort = 5173
)

$ErrorActionPreference = "Stop"
$RepoRoot = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $RepoRoot

$VenvPython = Join-Path $RepoRoot ".venv\Scripts\python.exe"
if (-not (Test-Path $VenvPython)) {
    Write-Host "[Civitas] Python virtual environment not found at .venv." -ForegroundColor Yellow
    Write-Host "  Run: uv venv .venv; uv pip install -e '.[dev]' --python .venv/Scripts/python.exe"
    exit 1
}

if (-not (Test-Path (Join-Path $RepoRoot "frontend\node_modules"))) {
    Write-Host "[Civitas] Frontend dependencies not installed." -ForegroundColor Yellow
    Write-Host "  Run: cd frontend; npm install"
    exit 1
}

if (-not $env:CIVITAS_DB_PATH) {
    $env:CIVITAS_DB_PATH = Join-Path $RepoRoot ".civitas\civitas.db"
}

Write-Host "[Civitas] Running preflight diagnostics..." -ForegroundColor Cyan
& $VenvPython -m backend.cli doctor
if ($LASTEXITCODE -ne 0) {
    Write-Host "[Civitas] Diagnostics reported an error. Fix the items above and re-run." -ForegroundColor Red
    exit $LASTEXITCODE
}

if ($DiagnosticsOnly) {
    exit 0
}

Write-Host "[Civitas] Starting FastAPI backend on http://127.0.0.1:$BackendPort (DB: $env:CIVITAS_DB_PATH)..." -ForegroundColor Green
$BackendProc = Start-Process -FilePath $VenvPython -ArgumentList "-m", "uvicorn", "backend.api.app:app", "--host", "127.0.0.1", "--port", "$BackendPort" -PassThru -NoNewWindow

Write-Host "[Civitas] Starting Vite frontend on http://127.0.0.1:$FrontendPort ..." -ForegroundColor Green
$FrontendProc = Start-Process -FilePath "npm.cmd" -ArgumentList "run", "dev", "--", "--host", "127.0.0.1", "--port", "$FrontendPort" -WorkingDirectory (Join-Path $RepoRoot "frontend") -PassThru -NoNewWindow

Write-Host ""
Write-Host "Civitas is running:" -ForegroundColor Cyan
Write-Host "  Web UI : http://127.0.0.1:$FrontendPort"
Write-Host "  API    : http://127.0.0.1:$BackendPort/api/diagnostics"
Write-Host "Press Ctrl+C to stop both processes."

try {
    Wait-Process -Id $BackendProc.Id, $FrontendProc.Id
} finally {
    if ($BackendProc -and -not $BackendProc.HasExited) { Stop-Process -Id $BackendProc.Id -Force -ErrorAction SilentlyContinue }
    if ($FrontendProc -and -not $FrontendProc.HasExited) { Stop-Process -Id $FrontendProc.Id -Force -ErrorAction SilentlyContinue }
}
