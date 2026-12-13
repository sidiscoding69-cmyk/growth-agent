# Placeholder until Milestone 2 / 10 — acquires lock and runs a batch.
param(
    [ValidateSet("morning", "afternoon", "evening", "manual")]
    [string]$Batch = "manual",
    [switch]$Live
)

$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
Set-Location $Root

$Python = Join-Path $Root ".venv\Scripts\python.exe"
if (-not (Test-Path $Python)) {
    Write-Error "Virtualenv missing. Create .venv and install the package first."
    exit 1
}

$LogDir = Join-Path $Root "data\logs"
New-Item -ItemType Directory -Force -Path $LogDir | Out-Null
$Stamp = Get-Date -Format "yyyyMMdd-HHmmss"
$LogFile = Join-Path $LogDir "batch-$Batch-$Stamp.log"

$DryFlag = if ($Live) { "--live" } else { "--dry-run" }
Write-Host "Launching batch=$Batch $DryFlag (Milestone 2 implements runner)"
& $Python -m app.cli run --batch $Batch $DryFlag 2>&1 | Tee-Object -FilePath $LogFile
exit $LASTEXITCODE
