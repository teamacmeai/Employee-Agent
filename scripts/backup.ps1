param(
    [string]$OutputDir = (Join-Path (Resolve-Path (Join-Path $PSScriptRoot "..")).Path "backups"),
    [string]$DatabaseUrl = $env:DATABASE_URL
)

$ErrorActionPreference = "Stop"

$RepoRoot = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
if (-not $DatabaseUrl) {
    $EnvFile = Join-Path $RepoRoot ".env"
    if (-not (Test-Path $EnvFile)) {
        $EnvFile = Join-Path $RepoRoot "server\.env"
    }
    if (Test-Path $EnvFile) {
        Get-Content $EnvFile | ForEach-Object {
            $line = $_.Trim()
            if ($line -match "^DATABASE_URL=(.+)$") {
                $DatabaseUrl = $Matches[1].Trim().Trim('"').Trim("'")
            }
        }
    }
}

if (-not $DatabaseUrl) {
    throw "DATABASE_URL is not set and was not found in .env."
}

New-Item -ItemType Directory -Force -Path $OutputDir | Out-Null
$Stamp = Get-Date -Format "yyyy-MM-dd_HHmmss"
$BackupFile = Join-Path $OutputDir "employee_agent_$Stamp.sql"

pg_dump --dbname="$DatabaseUrl" --no-owner --no-acl --file="$BackupFile"
if ($LASTEXITCODE -ne 0) {
    throw "pg_dump failed with exit code $LASTEXITCODE"
}

Write-Host "Backup written to $BackupFile"
