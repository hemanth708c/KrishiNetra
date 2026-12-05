<#
.SYNOPSIS
Waits for cloudflared to write its trycloudflare.com URL to logs\cloudflared.log,
then redeploys apps\web to Vercel Hobby if the URL changed since the last deploy.
#>

param(
    [string]$LogFile = "logs\cloudflared.log"
)

$ErrorActionPreference = "Stop"
$RepoRoot = Split-Path -Parent $PSScriptRoot
Set-Location $RepoRoot

$FullLog = Join-Path $RepoRoot $LogFile
$CacheFile = Join-Path $RepoRoot "logs\.last_tunnel_url"

$TunnelUrl = $null
for ($i = 0; $i -lt 30; $i++) {
    if (Test-Path $FullLog) {
        $content = Get-Content $FullLog -Raw -ErrorAction SilentlyContinue
        if ($content -match "https://[a-z0-9-]+\.trycloudflare\.com") {
            $TunnelUrl = $matches[0]
            break
        }
    }
    Start-Sleep -Seconds 1
}

if (-not $TunnelUrl) {
    Write-Error "Could not detect trycloudflare.com URL in $FullLog within 30 seconds."
    exit 1
}

Write-Host "Detected active Cloudflare Tunnel URL: $TunnelUrl"

$LastUrl = if (Test-Path $CacheFile) { (Get-Content $CacheFile -Raw).Trim() } else { "" }
if ($LastUrl -eq $TunnelUrl) {
    Write-Host "Vercel frontend is already synced to $TunnelUrl."
    exit 0
}

Write-Host "Tunnel URL changed. Updating Vercel production frontend (VITE_API_BASE_URL=$TunnelUrl)..."
$VercelCmd = Join-Path $env:APPDATA "npm\vercel.cmd"
if (-not (Test-Path $VercelCmd)) {
    $VercelCmd = "vercel"
}

Push-Location (Join-Path $RepoRoot "apps\web")
try {
    & $VercelCmd deploy --yes --prod --build-env "VITE_API_BASE_URL=$TunnelUrl"
    if ($LASTEXITCODE -ne 0) {
        throw "Vercel deploy failed with exit code $LASTEXITCODE"
    }
} finally {
    Pop-Location
}

Set-Content -Path $CacheFile -Value $TunnelUrl -NoNewline
Write-Host "Vercel frontend updated and synced to $TunnelUrl."
