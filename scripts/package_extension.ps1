param(
    [Parameter(Mandatory = $true)]
    [string]$ServerUrl
)

$ErrorActionPreference = "Stop"

$cleanUrl = $ServerUrl.TrimEnd("/")
$repoRoot = Split-Path -Parent $PSScriptRoot
$extDir = Join-Path $repoRoot "extension"
$distDir = Join-Path $repoRoot "dist"

$manifestPath = Join-Path $extDir "manifest.json"
$manifest = Get-Content -Raw -Path $manifestPath | ConvertFrom-Json
$version = $manifest.version

if (-not (Test-Path $distDir)) {
    New-Item -ItemType Directory -Path $distDir | Out-Null
}

$zipPath = Join-Path $distDir "employee-agent-extension-$version.zip"
$stageDir = Join-Path ([System.IO.Path]::GetTempPath()) ("ea-ext-" + [System.Guid]::NewGuid().ToString("N"))

try {
    Copy-Item -Path $extDir -Destination $stageDir -Recurse

    $stagedManifestPath = Join-Path $stageDir "manifest.json"
    $manifest.host_permissions = @("$cleanUrl/*")
    $manifest | ConvertTo-Json -Depth 5 | Set-Content -Path $stagedManifestPath -Encoding UTF8

    $stagedConfigPath = Join-Path $stageDir "config.js"
    $configContent = "export const SERVER_URL = `"$cleanUrl`";`r`nexport const VERSION = `"$version`";`r`n"
    Set-Content -Path $stagedConfigPath -Value $configContent -Encoding UTF8

    if (Test-Path $zipPath) {
        Remove-Item -Path $zipPath -Force
    }

    Compress-Archive -Path (Join-Path $stageDir "*") -DestinationPath $zipPath -Force
    Write-Host "Packaged: $zipPath (ServerUrl=$cleanUrl)"
}
finally {
    if (Test-Path $stageDir) {
        Remove-Item -Path $stageDir -Recurse -Force
    }
}
