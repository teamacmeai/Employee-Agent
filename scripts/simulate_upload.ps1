param(
    [string]$Server = "http://127.0.0.1:8000",
    [Parameter(Mandatory = $true)]
    [string]$Code,
    [Alias("Host")]
    [string]$TargetHost = "youtube.com",
    [int]$Seconds = 600,
    [string]$InstallId = "sim-install-001",
    [string]$ExtVersion = "0.1.0",
    [string]$Day = (Get-Date -Format "yyyy-MM-dd")
)

$body = @{
    install_id  = $InstallId
    ext_version = $ExtVersion
    days        = @(
        @{
            day   = $Day
            sites = @{
                $TargetHost = $Seconds
            }
        }
    )
} | ConvertTo-Json -Depth 5

$headers = @{
    "X-Employee-Code" = $Code
}

$uri = "$($Server.TrimEnd('/'))/api/usage"
$response = Invoke-RestMethod -Method Post -Uri $uri -Headers $headers -ContentType "application/json" -Body $body
$response | ConvertTo-Json -Compress
