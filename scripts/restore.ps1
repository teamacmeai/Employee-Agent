param(
    [Parameter(Mandatory = $true)]
    [string]$BackupFile,
    [string]$DatabaseUrl = $env:DATABASE_URL
)

$ErrorActionPreference = "Stop"

if (-not (Test-Path $BackupFile)) {
    throw "Backup file not found: $BackupFile"
}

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

psql "$DatabaseUrl" -v ON_ERROR_STOP=1 -f "$BackupFile"
if ($LASTEXITCODE -ne 0) {
    throw "psql restore failed with exit code $LASTEXITCODE"
}

Write-Host "Restored $BackupFile"
