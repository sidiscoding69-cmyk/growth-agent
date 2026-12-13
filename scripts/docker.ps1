# Hybrid Docker helpers for Oldo Growth Agent
param(
    [Parameter(Position = 0)]
    [ValidateSet("build", "up", "down", "test", "doctor", "batch", "logs", "health")]
    [string]$Command = "health"
)

$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
Set-Location $Root

switch ($Command) {
    "build" {
        docker compose build
    }
    "up" {
        docker compose up -d api
        docker compose ps
    }
    "down" {
        docker compose down
    }
    "test" {
        docker compose build api
        docker compose run --rm test
    }
    "doctor" {
        docker compose run --rm doctor
    }
    "batch" {
        docker compose run --rm batch
    }
    "logs" {
        docker compose logs -f api
    }
    "health" {
        try {
            Invoke-RestMethod -Uri "http://127.0.0.1:8787/api/health" | ConvertTo-Json -Compress
        } catch {
            Write-Host "API not reachable on http://127.0.0.1:8787 — run: .\scripts\docker.ps1 up"
            exit 1
        }
    }
}
