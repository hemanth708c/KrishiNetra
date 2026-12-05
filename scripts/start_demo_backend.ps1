<#
.SYNOPSIS
Starts the KrishiNetra FastAPI backend bound strictly to 127.0.0.1:8000 for Cloudflare Tunnel.
Loads .env.demo (without printing secrets) and starts a single worker so ResNet50 loads once.
#>

$ErrorActionPreference = "Stop"
$RepoRoot = Split-Path -Parent $PSScriptRoot
Set-Location $RepoRoot

$EnvFile = Join-Path $RepoRoot ".env.demo"
if (-not (Test-Path $EnvFile)) {
    Write-Error "Missing .env.demo in $RepoRoot. Copy docs/env.demo.example to .env.demo and fill your Neon & JWT settings."
    exit 1
}

Get-Content $EnvFile | ForEach-Object {
    $line = $_.Trim()
    if ($line -and -not $line.StartsWith("#") -and $line.Contains("=")) {
        $idx = $line.IndexOf("=")
        $name = $line.Substring(0, $idx).Trim()
        $val = $line.Substring($idx + 1).Trim()
        [Environment]::SetEnvironmentVariable($name, $val, "Process")
    }
}

$env:PYTHONPATH = "$RepoRoot;$RepoRoot\services\api"

Write-Host "Starting KrishiNetra demo backend on http://127.0.0.1:8000 (localhost-only behind Cloudflare Tunnel)..."
& "$RepoRoot\.venv\Scripts\uvicorn.exe" krishinetra_api.asgi:create_production_app --factory --host 127.0.0.1 --port 8000 --workers 1
