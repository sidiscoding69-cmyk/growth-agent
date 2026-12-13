# Offline prerequisite check for Oldo Growth Agent
$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
Set-Location $Root

$Python = Join-Path $Root ".venv\Scripts\python.exe"
if (-not (Test-Path $Python)) {
    Write-Host "Virtualenv missing. Run: python -m venv .venv && .\.venv\Scripts\pip install -e `".[dev]`""
    exit 1
}

& $Python -m app.cli doctor @args
exit $LASTEXITCODE
