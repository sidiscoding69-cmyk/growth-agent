# Run an OctoSift pnpm command with portable Node 22.24 on PATH (Windows).
# Usage (from repo root):
#   .\integrations\octosift\run-with-node.ps1 db:migrate
#   .\integrations\octosift\run-with-node.ps1 scan --once --json
#   .\integrations\octosift\run-with-node.ps1 dev:web

param(
  [Parameter(ValueFromRemainingArguments = $true)]
  [string[]]$PnPmArgs
)
$ErrorActionPreference = "Stop"
$root = (Resolve-Path (Join-Path $PSScriptRoot "..\..")).Path
$nodeDir = Join-Path $root "tools\node-22.24.0"
$repo = Join-Path $root "integrations\octosift\repo"
if (-not (Test-Path (Join-Path $nodeDir "node.exe"))) {
  throw "Portable Node missing at $nodeDir. Download Node 22.24+ win-x64 into tools/node-22.24.0"
}
if (-not (Test-Path (Join-Path $repo "package.json"))) {
  throw "OctoSift checkout missing at $repo"
}
$env:PATH = "$nodeDir;$env:APPDATA\npm;$env:PATH"
Set-Location $repo
Write-Host "node=$(node -v) cwd=$repo"
if (-not $PnPmArgs -or $PnPmArgs.Count -eq 0) {
  throw "Pass a pnpm script, e.g. db:migrate | scan --once --json | dev:web"
}
# Windows cannot run Unix-style "ENV=1 cmd" scripts (e.g. pnpm dev:web).
if ($PnPmArgs.Count -ge 1 -and $PnPmArgs[0] -eq "dev:web") {
  $env:NEXT_TELEMETRY_DISABLED = "1"
  $env:HOST = if ($env:HOST) { $env:HOST } else { "127.0.0.1" }
  $env:PORT = if ($env:PORT) { $env:PORT } else { "3005" }
  & pnpm exec next dev -H $env:HOST -p $env:PORT
} else {
  & pnpm @PnPmArgs
}
